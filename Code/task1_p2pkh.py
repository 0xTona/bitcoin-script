#!/usr/bin/env python3
"""
Task 1: Basic Script Execution (P2PKH) on Bitcoin Testnet4
using python-bitcoinlib (run on Linux / WSL / macOS).

Subcommands:
  create  Generate a private key, public key, and P2PKH address, then save to JSON.
  utxos   Check UTXOs funded to the P2PKH address via Blockstream Esplora API.
  spend   Build, sign (P2PKH), verify locally with VerifyScript, and broadcast a tx.
"""

import argparse
import json
import os
import re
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
    SIGHASH_ALL,
    CScript,
    SignatureHash,
)
from bitcoin.core.scripteval import (
    SCRIPT_VERIFY_LOW_S,
    SCRIPT_VERIFY_P2SH,
    SCRIPT_VERIFY_STRICTENC,
    VerifyScript,
)
from bitcoin.wallet import CBitcoinAddress, CBitcoinSecret, P2PKHBitcoinAddress

# python-bitcoinlib defaults to mainnet; switch immediately before any key/address ops.
SelectParams("testnet")

API_URLS = {
    "testnet4": "https://blockstream.info/testnet4/api",
    "testnet": "https://blockstream.info/testnet/api",
}

EXPLORER_URLS = {
    "testnet4": "https://blockstream.info/testnet4/tx",
    "testnet": "https://blockstream.info/testnet/tx",
}

DUST_LIMIT = 546
DEFAULT_FEE = 500
VERIFY_FLAGS = (SCRIPT_VERIFY_P2SH, SCRIPT_VERIFY_STRICTENC, SCRIPT_VERIFY_LOW_S)
TXID_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")


def ensure_testnet_params() -> None:
    """Ensure python-bitcoinlib global params are set to Bitcoin testnet."""
    SelectParams("testnet")


def validate_txid(txid: str) -> str:
    """Validate and normalize a 64-hex-character Bitcoin transaction ID."""
    cleaned = txid.strip()
    if not TXID_PATTERN.match(cleaned):
        raise ValueError(
            f"Invalid TXID '{txid}': expected 64 hexadecimal characters."
        )
    return cleaned.lower()


def resolve_network(requested: str | None, wallet_network: str) -> str:
    """Ensure CLI network selection stays consistent with the wallet's network."""
    if wallet_network not in API_URLS:
        raise ValueError(f"Unsupported network '{wallet_network}' in wallet file.")
    if requested is not None and requested != wallet_network:
        raise ValueError(
            f"Network mismatch: wallet uses '{wallet_network}', "
            f"but '--network {requested}' was requested."
        )
    return wallet_network


def api_get_json(url: str):
    """Perform an HTTP GET request and parse the JSON response."""
    req = urllib.request.Request(url, headers={"User-Agent": "task1-p2pkh/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error accessing {url}: {exc.reason}") from exc


def create_txin(txid: str, output_index: int) -> CMutableTxIn:
    """Build a mutable transaction input with little-endian TXID byte order."""
    if output_index < 0:
        raise ValueError("output_index must be >= 0")
    normalized_txid = validate_txid(txid)
    # lx() converts big-endian explorer TXID hex into Bitcoin's internal little-endian order.
    return CMutableTxIn(COutPoint(lx(normalized_txid), output_index))


def create_txout(amount_to_send: int, destination_address: str) -> CMutableTxOut:
    """Build a mutable transaction output locking satoshis to destination_address."""
    ensure_testnet_params()
    if amount_to_send <= 0:
        raise ValueError("amount_to_send must be > 0 satoshis")
    script_pubkey = CBitcoinAddress(destination_address).to_scriptPubKey()
    return CMutableTxOut(amount_to_send, script_pubkey)


def create_signed_transaction(
    txins: list[CMutableTxIn],
    txouts: list[CMutableTxOut],
    private_keys: list[CBitcoinSecret],
) -> CMutableTransaction:
    """Sign P2PKH inputs and verify every scriptSig locally via VerifyScript."""
    ensure_testnet_params()
    if not txins:
        raise ValueError("At least one transaction input is required.")
    if not txouts:
        raise ValueError("At least one transaction output is required.")
    if len(private_keys) not in (1, len(txins)):
        raise ValueError(
            f"Expected 1 or {len(txins)} private key(s), got {len(private_keys)}."
        )

    tx = CMutableTransaction(txins, txouts)

    for i, txin in enumerate(txins):
        private_key = private_keys[0] if len(private_keys) == 1 else private_keys[i]
        public_key = private_key.pub
        prev_script_pubkey = P2PKHBitcoinAddress.from_pubkey(
            public_key
        ).to_scriptPubKey()

        sighash = SignatureHash(prev_script_pubkey, tx, i, SIGHASH_ALL)
        sig = private_key.sign(sighash) + bytes([SIGHASH_ALL])
        txin.scriptSig = CScript([sig, public_key])

        VerifyScript(txin.scriptSig, prev_script_pubkey, tx, i, VERIFY_FLAGS)

    return tx


def broadcast_tx(tx: CMutableTransaction, network: str = "testnet4") -> str:
    """Broadcast a signed transaction as raw hex to the public explorer REST API."""
    if network not in API_URLS:
        raise ValueError(f"Unsupported network '{network}'.")

    url = f"{API_URLS[network]}/tx"
    raw_hex = tx.serialize().hex()
    req = urllib.request.Request(
        url,
        data=raw_hex.encode("utf-8"),
        headers={
            "Content-Type": "text/plain",
            "User-Agent": "task1-p2pkh/1.0",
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
    """Load wallet metadata and keys from a JSON file."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"Wallet file '{path}' not found. Run 'create' first.")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def restore_private_key(wallet: dict) -> tuple[CBitcoinSecret, P2PKHBitcoinAddress]:
    """Restore private key from WIF and verify consistency with stored wallet data."""
    ensure_testnet_params()
    private_key = CBitcoinSecret(wallet["private_key_wif"])
    address = P2PKHBitcoinAddress.from_pubkey(private_key.pub)

    if str(address) != wallet["p2pkh_address"]:
        raise RuntimeError(
            "Wallet mismatch: WIF private key does not match p2pkh_address."
        )
    if "private_key_hex" in wallet:
        # Compressed WIF bytes include a trailing 0x01 byte; compare the 32-byte secret.
        if bytes(private_key)[:32].hex() != wallet["private_key_hex"]:
            raise RuntimeError(
                "Wallet mismatch: private_key_wif does not match private_key_hex."
            )

    return private_key, address


def select_utxo(
    address: str,
    network: str,
    txid: str | None,
    output_index: int | None,
    utxo_value: int | None,
) -> tuple[str, int, int]:
    """Resolve UTXO details from CLI arguments or fetch from the explorer UTXO API."""
    if txid is not None and output_index is not None and utxo_value is not None:
        return validate_txid(txid), output_index, utxo_value

    if (txid is None) != (output_index is None):
        raise ValueError("Provide both --txid and --vout together, or omit both.")

    url = f"{API_URLS[network]}/address/{address}/utxo"
    utxos = api_get_json(url)
    if not utxos:
        raise RuntimeError(f"No UTXOs found for {address} on {network}.")

    if txid is not None and output_index is not None:
        normalized_txid = validate_txid(txid)
        matched = [
            u
            for u in utxos
            if u["txid"].lower() == normalized_txid and u["vout"] == output_index
        ]
        if not matched:
            raise RuntimeError(f"Specified UTXO {normalized_txid}:{output_index} not found.")
        chosen = matched[0]
    else:
        confirmed = [u for u in utxos if u.get("status", {}).get("confirmed", False)]
        chosen = confirmed[0] if confirmed else utxos[0]

    return chosen["txid"], chosen["vout"], chosen["value"]


def cmd_create(args: argparse.Namespace) -> None:
    """Generate a new P2PKH keypair and address and save them to a wallet JSON file."""
    ensure_testnet_params()
    if os.path.exists(args.wallet) and not args.force:
        print(
            f"Error: '{args.wallet}' already exists. Use --force to overwrite.",
            file=sys.stderr,
        )
        sys.exit(1)

    raw_secret = os.urandom(32)
    private_key = CBitcoinSecret.from_secret_bytes(raw_secret)
    public_key = private_key.pub
    address = P2PKHBitcoinAddress.from_pubkey(public_key)
    script_pubkey = address.to_scriptPubKey()

    wallet_data = {
        "network": args.network,
        "private_key_wif": str(private_key),
        "private_key_hex": raw_secret.hex(),
        "public_key_hex": public_key.hex(),
        "p2pkh_address": str(address),
        "script_pubkey_hex": script_pubkey.hex(),
    }

    with open(args.wallet, "w", encoding="utf-8") as f:
        json.dump(wallet_data, f, indent=2)

    print("Private Key:", private_key)
    print("Public Key:", public_key.hex())
    print("Bitcoin Address:", address)


def cmd_utxos(args: argparse.Namespace) -> None:
    """Query and display UTXOs belonging to the wallet's P2PKH address."""
    wallet = load_wallet(args.wallet)
    network = resolve_network(args.network, wallet.get("network", "testnet4"))
    address = wallet["p2pkh_address"]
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
    """Create, sign, locally verify, and optionally broadcast a P2PKH spend transaction."""
    wallet = load_wallet(args.wallet)
    network = resolve_network(args.network, wallet.get("network", "testnet4"))
    private_key, address = restore_private_key(wallet)

    txid, output_index, utxo_value = select_utxo(
        str(address), network, args.txid, args.vout, args.utxo_value
    )

    fee = args.fee
    amount_to_send = args.amount if args.amount is not None else (utxo_value - fee)

    if amount_to_send <= 0:
        raise ValueError("amount_to_send must be > 0 satoshis")
    if fee <= 0:
        raise ValueError("fee must be > 0 satoshis")
    if amount_to_send + fee > utxo_value:
        raise ValueError(
            f"Insufficient funds: utxo={utxo_value} sats, "
            f"need amount({amount_to_send}) + fee({fee})"
        )

    txin = create_txin(txid, output_index)
    txouts = [create_txout(amount_to_send, args.to)]

    change = utxo_value - amount_to_send - fee
    actual_fee = fee
    if change >= DUST_LIMIT:
        txouts.append(create_txout(change, str(address)))
        returned_change = change
    else:
        returned_change = 0
        if change > 0:
            actual_fee += change
            print(
                f"Note: leftover change ({change} sats) is below dust limit "
                f"({DUST_LIMIT} sats) and is added to miner fee."
            )

    tx = create_signed_transaction([txin], txouts, [private_key])

    print("Input UTXO     :", f"{txid}:{output_index} ({utxo_value} sats)")
    print("Send Output    :", f"{amount_to_send} sats -> {args.to}")
    if returned_change > 0:
        print("Change Output  :", f"{returned_change} sats -> {address}")
    print("Miner Fee      :", f"{actual_fee} sats")
    print("Raw TX Hex     :", tx.serialize().hex())

    if args.dry_run:
        print("Dry-run mode: transaction was NOT broadcast.")
        return

    broadcast_tx(tx, network=network)


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for create, utxos, and spend subcommands."""
    parser = argparse.ArgumentParser(
        description="Task 1: Basic Script Execution (P2PKH) on Bitcoin Testnet4"
    )
    parser.add_argument(
        "--wallet",
        default="p2pkh_wallet.json",
        help="Path to wallet JSON file (default: p2pkh_wallet.json)",
    )
    parser.add_argument(
        "--network",
        choices=["testnet4", "testnet"],
        default=None,
        help="Bitcoin test network: testnet4 (default) or testnet (Testnet3)",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    p_create = subparsers.add_parser("create", help="Create a P2PKH keypair and address")
    p_create.add_argument(
        "--force", action="store_true", help="Overwrite existing wallet file"
    )

    subparsers.add_parser("utxos", help="List UTXOs of the P2PKH address")

    p_spend = subparsers.add_parser("spend", help="Spend locked funds from P2PKH UTXO")
    p_spend.add_argument("--to", required=True, help="Recipient testnet address")
    p_spend.add_argument(
        "--amount",
        type=int,
        default=None,
        help="Amount to send in satoshis (default: sweep all minus fee)",
    )
    p_spend.add_argument(
        "--fee",
        type=int,
        default=DEFAULT_FEE,
        help=f"Transaction fee in satoshis (default: {DEFAULT_FEE})",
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
    """CLI entrypoint."""
    ensure_testnet_params()
    args = parse_args()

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
