# Network Device Automation & Monitor

A Python-based network automation script that SSHes into network devices, polls interface status, logs results, and sends automated email alerts on link failures.

Built as part of a DevOps/Network QA portfolio to demonstrate automation scripting skills applicable to network validation and lab infrastructure management.

---

## Architecture

```
inventory.json
     │
     ▼
network_monitor.py
     │
     ├── SSH via Netmiko ──► Network Device (Linux / SONiC / Cisco IOS / Arista)
     │                            │
     │                            └── Poll: ip link show / show interfaces status
     │
     ├── Parse interface states (UP / DOWN)
     │
     ├── Log results ──► logs/network_monitor_YYYYMMDD.log
     │
     ├── Save report ──► reports/scan_report_YYYYMMDD.json
     │
     └── Alert ──► Email via SMTP (if interfaces DOWN)
```

---

## Supported Device Types

| Device Type | `device_type` value | Command Used |
|---|---|---|
| Linux / SONiC | `linux` | `ip link show` |
| Cisco IOS | `cisco_ios` | `show interfaces status` |
| Arista EOS | `arista_eos` | `show interfaces status` |

---

## Project Structure

```
network-automation/
├── network_monitor.py     # Main automation script
├── inventory.json         # Device inventory (hosts, credentials)
├── config.json            # Email alert config (gitignored)
├── config.json.example    # Safe example config to commit
├── requirements.txt       # Python dependencies
├── .gitignore             # Excludes secrets and generated files
├── logs/                  # Auto-created — scan logs
└── reports/               # Auto-created — JSON scan reports
```

---

## Setup & Usage

### 1. Clone the repo
```bash
git clone https://github.com/Umar-cloud7/network-automation.git
cd network-automation
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure your devices
Edit `inventory.json` with your device IPs and credentials:
```json
[
  {
    "name": "switch-01",
    "host": "192.168.1.10",
    "device_type": "linux",
    "username": "admin",
    "password": "your_password"
  }
]
```

### 4. Run the script
```bash
# Basic scan
python network_monitor.py

# Scan with custom inventory file
python network_monitor.py --inventory my_devices.json

# Scan and save JSON report
python network_monitor.py --report
```

---

## Sample Output

```
==================================================================
  NETWORK MONITOR SCAN SUMMARY — 2025-08-15 14:32:10
==================================================================
  DEVICE               HOST             STATUS       TOTAL IFs  DOWN IFs
------------------------------------------------------------------
  ✅ switch-01          192.168.1.10     reachable    6          0
  ❌ router-01          192.168.1.1      reachable    4          1
  ✅ sonic-switch-01    192.168.1.20     reachable    8          0
==================================================================
  Total devices scanned : 3
  Devices reachable     : 3
  Total DOWN interfaces : 1
==================================================================

[WARNING] 1 device(s) have issues — sending alert
[INFO]    Alert email sent to alerts@yourdomain.com
```

---

## Email Alerts

Copy `config.json.example` to `config.json` and fill in your SMTP details:

```bash
cp config.json.example config.json
```

```json
{
  "email_enabled": true,
  "email_from": "your_email@gmail.com",
  "email_to": "alerts@yourdomain.com",
  "email_password": "your_gmail_app_password",
  "smtp_host": "smtp.gmail.com",
  "smtp_port": 587
}
```

> **Note:** For Gmail, use an [App Password](https://support.google.com/accounts/answer/185833), not your main password.

---

## Testing Without Real Hardware

You can test this script locally using Docker to simulate a Linux network device:

```bash
# Start a test SSH target container
docker run -d --name test-switch \
  -p 2222:22 \
  -e SSH_ENABLE_PASSWORD_AUTH=true \
  linuxserver/openssh-server

# Point inventory.json to localhost:2222
# Run scan
python network_monitor.py
```

---

## Skills Demonstrated

- Python scripting for network automation
- SSH-based device management using Netmiko
- Interface status polling and parsing (Linux/SONiC/Cisco)
- Structured logging and JSON report generation
- Email alerting via SMTP for link failure detection
- Secure credential management (gitignored secrets)
- CLI argument parsing with argparse

---

## Author

**Umar Farooque Shaikh**
- GitHub: [github.com/Umar-cloud7](https://github.com/Umar-cloud7)
- Email: umarsk0209@gmail.com
