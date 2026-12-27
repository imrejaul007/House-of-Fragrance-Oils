"""Render dedicated private staging units; never installs or starts services."""
import argparse
import re
from pathlib import Path

SERVICE = "house-staging-poll.service"
TIMER = "house-staging-poll.timer"


def render(root, user):
    # Do not allow systemd specifiers, environment expansion, whitespace,
    # line breaks, option injection or paths that escape the named checkout.
    root = str(root)
    if not re.fullmatch(r"/[A-Za-z0-9._/-]+",root) or str(Path(root))!=root or any(part in (".","..") for part in root.split("/")):
        raise ValueError("Use a canonical absolute checkout path without spaces")
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}",user):
        raise ValueError("Invalid existing deployment account")
    service = f"""[Unit]
Description=House of Fragrance Oils private staging poll and deployment
After=network-online.target docker.service
Wants=network-online.target

[Service]
Type=oneshot
User={user}
WorkingDirectory={root}
Environment=HOUSE_AUTO_STAGING=1
ExecStart=/usr/bin/bash {root}/scripts/poll-staging.sh --apply
TimeoutStartSec=30min
UMask=0077
"""
    timer = """[Unit]
Description=Check House of Fragrance Oils private staging updates every five minutes

[Timer]
OnCalendar=*:0/5
RandomizedDelaySec=30
Persistent=true
Unit=house-staging-poll.service

[Install]
WantedBy=timers.target
"""
    return {SERVICE:service,TIMER:timer}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("account")
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    try:
        for name,text in render(args.root,args.account).items():
            with (args.destination/name).open("x",encoding="utf-8") as handle:
                handle.write(text)
    except (ValueError,OSError) as exc:
        raise SystemExit("Cannot render staging unit files: "+str(exc)) from None
