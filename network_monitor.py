#!/usr/bin/env python3
"""
=============================================================
Network Device Automation & Monitor Script
Author  : Umar Farooque Shaikh
GitHub  : github.com/Umar-cloud7
Purpose : SSH into network devices, poll interface status,
          log results, and alert on link failures.
Libs    : netmiko, smtplib, logging, argparse
=============================================================
"""

import os
import json
import logging
import smtplib
import argparse
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

try:
    from netmiko import ConnectHandler, NetMikoTimeoutException, NetMikoAuthenticationException
except ImportError:
    print("[ERROR] netmiko not installed. Run: pip install netmiko")
    exit(1)

# ─────────────────────────────────────────────
# LOGGING SETUP
# ─────────────────────────────────────────────
LOG_DIR = "logs"
os.makedirs(LOG_DIR, exist_ok=True)

log_filename = os.path.join(LOG_DIR, f"network_monitor_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_filename),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# LOAD DEVICE INVENTORY
# ─────────────────────────────────────────────
def load_inventory(inventory_file: str) -> list:
    """Load device inventory from JSON file."""
    try:
        with open(inventory_file, "r") as f:
            devices = json.load(f)
        logger.info(f"Loaded {len(devices)} device(s) from inventory: {inventory_file}")
        return devices
    except FileNotFoundError:
        logger.error(f"Inventory file not found: {inventory_file}")
        return []
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in inventory file: {e}")
        return []


# ─────────────────────────────────────────────
# CONNECT & POLL INTERFACES
# ─────────────────────────────────────────────
def get_interface_status(device: dict) -> dict:
    """
    SSH into a network device and retrieve interface status.
    Returns dict with device info and interface states.
    """
    result = {
        "host": device["host"],
        "hostname": device.get("name", device["host"]),
        "status": "unreachable",
        "interfaces": [],
        "down_interfaces": [],
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    connection_params = {
        "device_type": device.get("device_type", "linux"),
        "host":        device["host"],
        "username":    device["username"],
        "password":    device.get("password", ""),
        "key_file":    device.get("key_file", ""),
        "port":        device.get("port", 22),
        "timeout":     device.get("timeout", 10),
    }

    # Remove empty optional fields
    if not connection_params["key_file"]:
        del connection_params["key_file"]
    if not connection_params["password"] and "key_file" not in connection_params:
        logger.warning(f"No auth method provided for {device['host']}")

    try:
        logger.info(f"Connecting to {result['hostname']} ({device['host']})...")
        connection = ConnectHandler(**connection_params)

        # Pull interface status — works on Linux, Cisco IOS, Arista, SONiC
        device_type = device.get("device_type", "linux")

        if "linux" in device_type or "sonic" in device_type:
            output = connection.send_command("ip link show")
            interfaces = parse_linux_interfaces(output)
        elif "cisco" in device_type or "arista" in device_type:
            output = connection.send_command("show interfaces status")
            interfaces = parse_cisco_interfaces(output)
        else:
            output = connection.send_command("ip link show")
            interfaces = parse_linux_interfaces(output)

        connection.disconnect()

        result["status"] = "reachable"
        result["interfaces"] = interfaces
        result["down_interfaces"] = [i for i in interfaces if i["state"].upper() == "DOWN"]

        logger.info(f"  {result['hostname']}: {len(interfaces)} interfaces found, "
                    f"{len(result['down_interfaces'])} DOWN")

    except NetMikoTimeoutException:
        logger.error(f"  TIMEOUT connecting to {result['hostname']} ({device['host']})")
        result["status"] = "timeout"

    except NetMikoAuthenticationException:
        logger.error(f"  AUTH FAILED for {result['hostname']} ({device['host']})")
        result["status"] = "auth_failed"

    except Exception as e:
        logger.error(f"  ERROR on {result['hostname']}: {e}")
        result["status"] = f"error: {str(e)}"

    return result


# ─────────────────────────────────────────────
# PARSERS
# ─────────────────────────────────────────────
def parse_linux_interfaces(output: str) -> list:
    """
    Parse 'ip link show' output on Linux / SONiC devices.
    Example line: 2: eth0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500
    """
    interfaces = []
    lines = output.splitlines()

    for line in lines:
        # Lines starting with a number are interface entries
        if line and line[0].isdigit():
            parts = line.split(":")
            if len(parts) >= 3:
                iface_name = parts[1].strip()
                flags = parts[2].strip()
                state = "UP" if "UP" in flags and "LOWER_UP" in flags else "DOWN"
                interfaces.append({
                    "name":  iface_name,
                    "state": state,
                    "flags": flags.split("<")[1].rstrip(">") if "<" in flags else flags
                })

    return interfaces


def parse_cisco_interfaces(output: str) -> list:
    """
    Parse 'show interfaces status' output on Cisco IOS / Arista EOS.
    Example line: Gi0/0   connected   1    a-full a-100  10/100BaseTX
    """
    interfaces = []
    lines = output.splitlines()

    for line in lines:
        if line.strip() and not line.startswith("Port"):
            parts = line.split()
            if len(parts) >= 2:
                iface_name = parts[0]
                state_raw  = parts[1].lower()
                state = "UP" if state_raw in ("connected", "up") else "DOWN"
                interfaces.append({
                    "name":  iface_name,
                    "state": state,
                    "flags": state_raw
                })

    return interfaces


# ─────────────────────────────────────────────
# ALERT — EMAIL
# ─────────────────────────────────────────────
def send_alert_email(down_results: list, config: dict) -> None:
    """Send email alert listing all devices with down interfaces."""
    if not config.get("email_enabled", False):
        logger.info("Email alerts disabled in config.")
        return

    if not down_results:
        logger.info("No down interfaces — no alert email sent.")
        return

    subject = f"[ALERT] Network Monitor — {len(down_results)} Device(s) Have DOWN Interfaces"

    body_lines = [
        "Network Automation Monitor — Alert Report",
        f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "=" * 60,
        ""
    ]

    for result in down_results:
        body_lines.append(f"Device   : {result['hostname']} ({result['host']})")
        body_lines.append(f"Status   : {result['status']}")
        body_lines.append(f"Down IFs : {len(result['down_interfaces'])}")
        for iface in result["down_interfaces"]:
            body_lines.append(f"  - {iface['name']} → {iface['state']}")
        body_lines.append("")

    body = "\n".join(body_lines)

    try:
        msg = MIMEMultipart()
        msg["From"]    = config["email_from"]
        msg["To"]      = config["email_to"]
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP(config["smtp_host"], config.get("smtp_port", 587)) as server:
            server.starttls()
            server.login(config["email_from"], config["email_password"])
            server.send_message(msg)

        logger.info(f"Alert email sent to {config['email_to']}")

    except Exception as e:
        logger.error(f"Failed to send alert email: {e}")


# ─────────────────────────────────────────────
# SAVE REPORT
# ─────────────────────────────────────────────
def save_report(results: list, output_dir: str = "reports") -> str:
    """Save full scan results to JSON report file."""
    os.makedirs(output_dir, exist_ok=True)
    report_file = os.path.join(
        output_dir,
        f"scan_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    )
    with open(report_file, "w") as f:
        json.dump(results, f, indent=2)

    logger.info(f"Report saved to: {report_file}")
    return report_file


# ─────────────────────────────────────────────
# PRINT SUMMARY TABLE
# ─────────────────────────────────────────────
def print_summary(results: list) -> None:
    """Print a clean summary table to terminal."""
    print("\n" + "=" * 65)
    print(f"  NETWORK MONITOR SCAN SUMMARY — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 65)
    print(f"  {'DEVICE':<20} {'HOST':<16} {'STATUS':<12} {'TOTAL IFs':<10} {'DOWN IFs'}")
    print("-" * 65)

    total_down = 0
    for r in results:
        total_ifs = len(r["interfaces"])
        down_ifs  = len(r["down_interfaces"])
        total_down += down_ifs
        status_icon = "✅" if r["status"] == "reachable" and down_ifs == 0 else "❌"
        print(f"  {status_icon} {r['hostname']:<18} {r['host']:<16} "
              f"{r['status']:<12} {total_ifs:<10} {down_ifs}")

    print("=" * 65)
    print(f"  Total devices scanned : {len(results)}")
    print(f"  Devices reachable     : {sum(1 for r in results if r['status'] == 'reachable')}")
    print(f"  Total DOWN interfaces : {total_down}")
    print("=" * 65 + "\n")


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Network Device Automation — Poll interface status and alert on failures"
    )
    parser.add_argument(
        "--inventory", "-i",
        default="inventory.json",
        help="Path to device inventory JSON file (default: inventory.json)"
    )
    parser.add_argument(
        "--config", "-c",
        default="config.json",
        help="Path to config JSON file for email alerts (default: config.json)"
    )
    parser.add_argument(
        "--report", "-r",
        action="store_true",
        help="Save scan results to JSON report file"
    )
    args = parser.parse_args()

    logger.info("=" * 50)
    logger.info("Network Automation Monitor — Starting Scan")
    logger.info("=" * 50)

    # Load devices
    devices = load_inventory(args.inventory)
    if not devices:
        logger.error("No devices to scan. Check your inventory.json file.")
        return

    # Load config
    config = {}
    if os.path.exists(args.config):
        with open(args.config) as f:
            config = json.load(f)

    # Poll all devices
    results = []
    for device in devices:
        result = get_interface_status(device)
        results.append(result)

    # Print summary
    print_summary(results)

    # Alert on down interfaces
    down_results = [r for r in results if r["down_interfaces"] or r["status"] != "reachable"]
    if down_results:
        logger.warning(f"{len(down_results)} device(s) have issues — sending alert")
        send_alert_email(down_results, config)
    else:
        logger.info("All interfaces UP — no alerts needed")

    # Save report
    if args.report:
        save_report(results)

    logger.info("Scan complete.")


if __name__ == "__main__":
    main()
