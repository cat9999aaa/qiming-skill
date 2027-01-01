"""Small wrapper for supported Orca CLI commands; no new permission system."""
import argparse
import subprocess
if __package__:
    from .cli_help import select, parser as localized_parser
else:
    from cli_help import select, parser as localized_parser

def timeout(value):
    n=int(value)
    if not 1 <= n <= 600:
        raise argparse.ArgumentTypeError("timeout must be 1–600 seconds")
    return n

def build_command(argv=None):
    argv,t=select(argv)
    parser=localized_parser(t,"orca")
    parser.add_argument("--binary", default="orca", help=t("binary"))
    sub=parser.add_subparsers(dest="action", required=True)
    p=sub.add_parser("profile", help="set the execution mode for one named bot")
    p.add_argument("--bot",required=True,help=t("bot"))
    p.add_argument("--mode",choices=("self","workers","default"),required=True,help=t("mode"))
    p.add_argument("--environment",help=t("environment"))
    p=sub.add_parser("send",help=t("send"), description=t("send"), add_help=False)
    p.add_argument("-h","--help",action="help",help=t("help"))
    p._optionals.title=t("options")
    p.add_argument("--session",required=True,help=t("session"))
    p.add_argument("--text",required=True,help=t("text"))
    p.add_argument("--environment",help=t("environment"))
    p=sub.add_parser("wait",help=t("wait"), description=t("wait"), add_help=False)
    p.add_argument("-h","--help",action="help",help=t("help"))
    p._optionals.title=t("options")
    p.add_argument("--request",required=True,help=t("request"))
    p.add_argument("--environment",help=t("environment"))
    p.add_argument("--timeout",type=timeout,default=60,help=t("timeout"))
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
