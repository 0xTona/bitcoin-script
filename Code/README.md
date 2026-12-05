# Cài đặt môi trường & thư viện (WSL / Linux / macOS)

> **Lưu ý:** `python-bitcoinlib` cần OpenSSL động (`libssl`) nên trên Windows hãy chạy trong **WSL (Ubuntu)**.

Mở terminal WSL và cài gói `venv` (chỉ cần làm 1 lần nếu chưa có):

```bash
sudo apt update && sudo apt install -y python3.14-venv
```

Di chuyển vào thư mục `Code/`, tạo `venv`, kích hoạt và cài `python-bitcoinlib`:

```bash
cd /mnt/c/Code/School/Blockchain/bitcoin-script/Code
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

# Task 1: Basic Script Execution (P2PKH)

Script `task1_p2pkh.py` sử dụng thư viện **`python-bitcoinlib`** để thực hiện đầy đủ quy trình Task 1 trên **Bitcoin Testnet4** (mặc định): tạo cặp khóa và địa chỉ **P2PKH**, kiểm tra UTXO, ký giao dịch chi tiêu, xác thực cục bộ bằng `VerifyScript` và broadcast lên mạng qua Blockstream Esplora Testnet4 API.

## Hướng dẫn sử dụng (Testnet4)

### Bước 1: Tạo địa chỉ P2PKH

```bash
python task1_p2pkh.py create
```

Lệnh này sinh 1 private key (`CBitcoinSecret`), suy ra public key, `scriptPubKey` (`OP_DUP OP_HASH160 <pubKeyHash> OP_EQUALVERIFY OP_CHECKSIG`), địa chỉ P2PKH (`m...` hoặc `n...`) và lưu vào file `p2pkh_wallet.json` với mạng mặc định `testnet4`.

### Bước 2: Nạp Testnet4 BTC từ Faucet và kiểm tra UTXO

1. Copy **P2PKH Address** (`m/n...`) vừa tạo và nạp coin từ Testnet4 faucet:
   - https://mempool.space/testnet4/faucet
   - https://faucet.testnet4.dev/
2. Kiểm tra UTXO đã về ví:

```bash
python task1_p2pkh.py utxos
```

### Bước 3: Chi tiêu (Spend) từ địa chỉ P2PKH

Chạy thử (ký và xác thực cục bộ bằng `VerifyScript`, **chưa** broadcast):

```bash
python task1_p2pkh.py spend --to <dia_chi_nhan> --dry-run
```

Broadcast giao dịch thật lên mạng Testnet4:

```bash
# Chuyển toàn bộ UTXO đầu tiên (trừ phí mặc định 500 sats):
python task1_p2pkh.py spend --to <dia_chi_nhan>

# Hoặc chỉ định rõ số tiền (satoshis), phí và UTXO cụ thể:
python task1_p2pkh.py spend --to <dia_chi_nhan> --amount 5000 --fee 500 --txid <txid> --vout 0
```

- Hỗ trợ địa chỉ nhận dạng `m/n...` (P2PKH), `2...` (P2SH), và `tb1...` (Bech32).
- Nếu còn tiền thừa (`>= 546 sats`), script tự động tạo output tiền thối trả về chính địa chỉ P2PKH nguồn; nếu `< 546 sats` (dưới ngưỡng dust), phần dư được gộp vào miner fee.
- Sau khi broadcast thành công, script in ra **TXID** và link xem trên `https://blockstream.info/testnet4/tx/<txid>`.


---

# Task 2: 2-of-2 Multisignature Transactions (P2SH)

Script `task2_multisig.py` sử dụng thư viện **`python-bitcoinlib`** để thực hiện đầy đủ quy trình Task 2 trên **Bitcoin Testnet4** (mặc định): tạo địa chỉ **2-of-2 Multisig (P2SH)**, kiểm tra UTXO, ký giao dịch bằng cả 2 private key, xác thực cục bộ bằng `VerifyScript` và broadcast lên mạng qua Blockstream Esplora Testnet4 API.



## Hướng dẫn sử dụng (Testnet4)

### Bước 1: Tạo địa chỉ 2-of-2 Multisig

```bash
python task2_multisig.py create
```

Lệnh này sinh 2 private key (`CBitcoinSecret`), 2 public key, `redeem_script` (`OP_2 <pub1> <pub2> OP_2 OP_CHECKMULTISIG`), địa chỉ P2SH (`2...`) và lưu vào file `multisig_wallet.json` với mạng mặc định `testnet4`.

### Bước 2: Nạp Testnet4 BTC từ Faucet và kiểm tra UTXO

1. Copy **Multisig Address** (`2...`) vừa tạo và nạp coin từ Testnet4 faucet:
   - https://mempool.space/testnet4/faucet
   - https://faucet.testnet4.dev/
2. Kiểm tra UTXO đã về ví:

```bash
python task2_multisig.py utxos
```

### Bước 3: Chi tiêu (Spend) từ địa chỉ Multisig

Chạy thử (ký và xác thực cục bộ bằng `VerifyScript`, **chưa** broadcast):

```bash
python task2_multisig.py spend --to <dia_chi_nhan> --dry-run
```

Broadcast giao dịch thật lên mạng Testnet4:

```bash
# Chuyển toàn bộ UTXO đầu tiên (trừ phí mặc định 500 sats):
python task2_multisig.py spend --to <dia_chi_nhan>

# Hoặc chỉ định rõ số tiền (satoshis), phí và UTXO cụ thể:
python task2_multisig.py spend --to <dia_chi_nhan> --amount 5000 --fee 500 --txid <txid> --vout 0
```

- Hỗ trợ địa chỉ nhận dạng `m/n...` (P2PKH), `2...` (P2SH), và `tb1...` (Bech32).
- Nếu còn tiền thừa (`>= 546 sats`), script tự động tạo output tiền thối trả về chính địa chỉ multisig.
- Sau khi broadcast thành công, script in ra **TXID** và link xem trên `https://blockstream.info/testnet4/tx/<txid>`.

# Lưu ý

- Dùng `--wallet <path>` nếu muốn chỉ định file ví khác `p2pkh_wallet.json` (task 1), `multisig_wallet.json` (task 2).
- Dùng `--force` khi chạy `create` để ghi đè file ví cũ.
- Không commit hoặc chia sẻ  `p2pkh_wallet.json` (task 1), `multisig_wallet.json` (task 2) lên repository công khai.

