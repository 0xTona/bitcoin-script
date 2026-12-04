#!/usr/bin/env python3
"""
Task 2: 2-of-2 Multisignature (P2SH) Transactions on Bitcoin Testnet4
using python-bitcoinlib (run on Linux / WSL / macOS).

Subcommands:
  create  Generate 2 private keys, a 2-of-2 multisig redeem script, and a P2SH address.
  utxos   Check UTXOs funded to the multisig address via Mempool.space API.
  spend   Build, sign (2-of-2), verify with VerifyScript, and broadcast a transaction.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

from bitcoin import SelectParams
from bitcoin.core import (
    CMutableTransaction,
    CMutableTxIn,
    CMutableTxOut,
    COutPoint,
    lx,
)
from bitcoin.core.script import (
    OP_0,
    OP_2,
    OP_CHECKMULTISIG,
    SIGHASH_ALL,
    CScript,
    SignatureHash,
)
from bitcoin.core.scripteval import SCRIPT_VERIFY_P2SH, VerifyScript
from bitcoin.wallet import CBitcoinAddress, CBitcoinSecret, P2SHBitcoinAddress

API_URLS = {
    "testnet4": "https://blockstream.info/testnet4/api"
}

EXPLORER_URLS = {
    "testnet4": "https://blockstream.info/testnet4/tx"
}

DUST_LIMIT = 546


def api_get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "task2-multisig/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error accessing {url}: {exc.reason}") from exc


def create_txin(txid: str, output_index: int) -> CMutableTxIn:
    return CMutableTxIn(COutPoint(lx(txid), output_index))


def create_txout(amount_to_send: int, destination_address: str) -> CMutableTxOut:
    return CMutableTxOut(
        amount_to_send, CBitcoinAddress(destination_address).to_scriptPubKey()
    )


def create_signed_transaction(
    txins: list[CMutableTxIn],
    txouts: list[CMutableTxOut],
    private_keys: list[CBitcoinSecret],
    redeem_script: CScript,
) -> CMutableTransaction:
    tx = CMutableTransaction(txins, txouts)
    multisig_address = P2SHBitcoinAddress.from_redeemScript(redeem_script)

    for i, txin in enumerate(txins):
        sighash = SignatureHash(redeem_script, tx, i, SIGHASH_ALL)
        sigs = [pk.sign(sighash) + bytes([SIGHASH_ALL]) for pk in private_keys]
        # OP_0 is required due to Bitcoin's OP_CHECKMULTISIG off-by-one bug
        txin.scriptSig = CScript([OP_0, *sigs, redeem_script])
        VerifyScript(
            txin.scriptSig,
            multisig_address.to_scriptPubKey(),
            tx,
            i,
            (SCRIPT_VERIFY_P2SH,),
        )

    return tx


def broadcast_tx(tx: CMutableTransaction, network: str = "testnet4") -> str:
    url = f"{API_URLS[network]}/tx"
    raw_hex = tx.serialize().hex()
    req = urllib.request.Request(
        url,
        data=raw_hex.encode("utf-8"),
        headers={
            "Content-Type": "text/plain",
            "User-Agent": "task2-multisig/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            txid_out = resp.read().decode("utf-8").strip()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Broadcast failed (HTTP {exc.code}): {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error broadcasting to {url}: {exc.reason}") from exc

    print("Broadcast TXID:", txid_out)
    print("Explorer:", f"{EXPLORER_URLS[network]}/{txid_out}")
    return txid_out


def load_wallet(path: str) -> dict:
    if not os.path.exists(path):
        raise FileNotFoundError(f"Wallet file '{path}' not found. Run 'create' first.")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def cmd_create(args: argparse.Namespace) -> None:
    if os.path.exists(args.wallet) and not args.force:
        print(
            f"Error: '{args.wallet}' already exists. Use --force to overwrite.",
            file=sys.stderr,
        )
        sys.exit(1)

    # Generate two random private keys
    private_key1 = CBitcoinSecret.from_secret_bytes(os.urandom(32))
    private_key2 = CBitcoinSecret.from_secret_bytes(os.urandom(32))

    # Derive the public keys
    public_key1 = private_key1.pub
    public_key2 = private_key2.pub

    # Create a 2-of-2 multisig redeem script
    redeem_script = CScript([OP_2, public_key1, public_key2, OP_2, OP_CHECKMULTISIG])

    # Create a P2SH address from the redeem script
    address = P2SHBitcoinAddress.from_redeemScript(redeem_script)

    # Save keys, redeem script, and address to JSON for later use by 'utxos' and 'spend'
    wallet_data = {
        "network": args.network,
        "private_key1_wif": str(private_key1),
        "private_key2_wif": str(private_key2),
        "public_key1_hex": public_key1.hex(),
        "public_key2_hex": public_key2.hex(),
        "redeem_script_hex": redeem_script.hex(),
        "multisig_address": str(address),
    }

    with open(args.wallet, "w", encoding="utf-8") as f:
        json.dump(wallet_data, f, indent=2)

    print("Private Key 1:", private_key1)
    print("Private Key 2:", private_key2)
    print("Redeem Script:", redeem_script.hex())
    print("Multisig Address:", address)


def cmd_utxos(args: argparse.Namespace) -> None:
    wallet = load_wallet(args.wallet)
    address = wallet["multisig_address"]
    network = args.network or wallet.get("network", "testnet4")
    url = f"{API_URLS[network]}/address/{address}/utxo"

    utxos = api_get_json(url)
    print(f"Address : {address} ({network})")
    if not utxos:
        print("No UTXOs found. Send testnet BTC to this address from a faucet first.")
        return

    total = 0
    for i, u in enumerate(utxos):
        confirmed = u.get("status", {}).get("confirmed", False)
        val = u["value"]
        total += val
        print(
            f"[{i}] txid={u['txid']}  vout={u['vout']}  value={val} sats  confirmed={confirmed}"
        )
    print(f"Total   : {total} sats")


def cmd_spend(args: argparse.Namespace) -> None:
    wallet = load_wallet(args.wallet)
    network = args.network or wallet.get("network", "testnet4")

    # Private keys and multisig address from the previous step
    private_key1 = CBitcoinSecret(wallet["private_key1_wif"])
    private_key2 = CBitcoinSecret(wallet["private_key2_wif"])
    redeem_script = CScript(bytes.fromhex(wallet["redeem_script_hex"]))
    address = P2SHBitcoinAddress.from_redeemScript(redeem_script)

    if str(address) != wallet["multisig_address"]:
        raise RuntimeError("Wallet mismatch: redeem_script does not match multisig_address.")

    txid = args.txid
    output_index = args.vout
    utxo_value = args.utxo_value

    # Auto-fetch UTXO details from Mempool.space API if not fully provided via CLI
    if txid is None or output_index is None or utxo_value is None:
        url = f"{API_URLS[network]}/address/{address}/utxo"
        utxos = api_get_json(url)
        if not utxos:
            raise RuntimeError(f"No UTXOs found for {address} on {network}.")
        if txid is not None and output_index is not None:
            matched = [u for u in utxos if u["txid"] == txid and u["vout"] == output_index]
            if not matched:
                raise RuntimeError(f"Specified UTXO {txid}:{output_index} not found.")
            chosen = matched[0]
        else:
            chosen = utxos[0]
        txid = chosen["txid"]
        output_index = chosen["vout"]
        utxo_value = chosen["value"]

    fee = args.fee
    destination_address = args.to
    amount_to_send = args.amount if args.amount is not None else (utxo_value - fee)

    if amount_to_send <= 0:
        raise ValueError("amount_to_send must be > 0")
    if fee <= 0:
        raise ValueError("fee must be > 0")
    if amount_to_send + fee > utxo_value:
        raise ValueError(
            f"Insufficient funds: utxo={utxo_value} sats, need amount({amount_to_send}) + fee({fee})"
        )

    # Create a transaction input (UTXO)
    txin = create_txin(txid, output_index)

    # Create a transaction output to the desired destination
    txout = create_txout(amount_to_send, destination_address)

    # Return leftover change (>= dust limit) back to the multisig address so it isn't lost as miner fee
    txouts = [txout]
    change = utxo_value - amount_to_send - fee
    if change >= DUST_LIMIT:
        txouts.append(create_txout(change, str(address)))

    # Create the transaction
    tx = create_signed_transaction(
        [txin], txouts, [private_key1, private_key2], redeem_script
    )

    print("Raw TX Hex:", tx.serialize().hex())
    if args.dry_run:
        print("Dry-run mode: transaction was NOT broadcast.")
        return

    # Broadcast the transaction
    broadcast_tx(tx, network=network)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Task 2: 2-of-2 Multisignature (P2SH) on Bitcoin Testnet4"
    )
    parser.add_argument(
        "--wallet",
        default="multisig_wallet.json",
        help="Path to wallet JSON file (default: multisig_wallet.json)",
    )
    parser.add_argument(
        "--network",
        choices=["testnet", "testnet4"],
        default=None,
        help="Bitcoin test network: testnet4 (default) or testnet (Testnet3)",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    p_create = subparsers.add_parser("create", help="Create a 2-of-2 multisig address")
    p_create.add_argument(
        "--force", action="store_true", help="Overwrite existing wallet file"
    )

    subparsers.add_parser("utxos", help="List UTXOs of the multisig address")

    p_spend = subparsers.add_parser("spend", help="Spend locked funds from multisig")
    p_spend.add_argument("--to", required=True, help="Recipient testnet address")
    p_spend.add_argument(
        "--amount",
        type=int,
        default=None,
        help="Amount to send in satoshis (default: sweep all minus fee)",
    )
    p_spend.add_argument(
        "--fee", type=int, default=500, help="Transaction fee in satoshis (default: 500)"
    )
    p_spend.add_argument("--txid", default=None, help="UTXO transaction ID (optional)")
    p_spend.add_argument(
        "--vout", type=int, default=None, help="UTXO output index (optional)"
    )
    p_spend.add_argument(
        "--utxo-value",
        type=int,
        default=None,
        help="UTXO value in satoshis (optional; auto-fetched if omitted)",
    )
    p_spend.add_argument(
        "--dry-run",
        action="store_true",
        help="Build, sign, and verify locally without broadcasting",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()
    # Both Testnet3 and Testnet4 share the same address/WIF params in python-bitcoinlib
    SelectParams("testnet")

    if args.command == "create":
        if args.network is None:
            args.network = "testnet4"
        cmd_create(args)
    elif args.command == "utxos":
        cmd_utxos(args)
    elif args.command == "spend":
        cmd_spend(args)


if __name__ == "__main__":
    main()
