"""Grant or revoke operator rights: python -m scripts.set_operator <username> [--revoke]

Operators can hide and un-hide any post. The API has no route that changes this flag.
"""
import argparse
import sys

from app import models
from app.database import SessionLocal


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("username")
    parser.add_argument("--revoke", action="store_true")
    args = parser.parse_args(argv)
    with SessionLocal() as db:
        user = db.query(models.User).filter_by(username=args.username.lower()).first()
        if user is None:
            print(f"No member named {args.username}", file=sys.stderr)
            return 1
        user.is_operator = not args.revoke
        db.commit()
    print(f"{args.username} is {'no longer' if args.revoke else 'now'} an operator")
    return 0


if __name__ == "__main__":
    sys.exit(main())
