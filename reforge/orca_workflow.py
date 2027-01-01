"""Small wrapper for supported Orca CLI commands; no new permission system."""
import argparse
import subprocess

def timeout(value):
    n=int(value)
    if not 1 <= n <= 600:
        raise argparse.ArgumentTypeError("timeout must be 1–600 seconds")
    return n

def build_command(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", default="orca", help="use orca-ide on Linux outside Orca")
    sub=parser.add_subparsers(dest="action", required=True)
    p=sub.add_parser("profile", help="set the execution mode for one named bot")
    p.add_argument("--bot",required=True)
    p.add_argument("--mode",choices=("self","workers","default"),required=True)
    p.add_argument("--environment")
    p=sub.add_parser("send",help="submit one authorized message to a chat")
    p.add_argument("--session",required=True)
    p.add_argument("--text",required=True)
    p.add_argument("--environment")
    p=sub.add_parser("wait",help="wait for the original returned request ID")
    p.add_argument("--request",required=True)
    p.add_argument("--environment")
    p.add_argument("--timeout",type=timeout,default=60)
    args=parser.parse_args(argv)
    if args.action=="profile":
        body=["bot","set","--bot",args.bot,"--code-work",args.mode]
    elif args.action=="send":
        body=["agent","send",args.session,args.text]
    else:
        body=["agent","wait",args.request]
    if args.environment:
        body.extend(["--environment",args.environment])
    if args.action=="wait":
        body.extend(["--timeout",str(args.timeout)])
    return [args.binary,*body,"--json"]

def main():
    # Preserve the CLI's actual exit code and output. Never auto-resend,
    # automatically approve or reinterpret refusals.
    return subprocess.run(build_command(),check=False).returncode

if __name__=="__main__":
    raise SystemExit(main())
