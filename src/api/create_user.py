"""Create an account from the server's own command line. Run:  python -m src.api.create_user"""

import getpass

from src.api import auth


def main() -> None:
    try:
        username = auth.valid_username(input("Username: "))
        full_name = auth.valid_full_name(input("Full name: "))
        password = getpass.getpass("Password (hidden): ")
        auth.valid_password(password, getpass.getpass("Confirm password: "), username)
        created = auth.create_user(full_name, username, password)
        print(f"Account '{username}' created." if created else "That username is already taken.")
    except auth.HTTPException as error:
        print(error.detail)


if __name__ == "__main__":
    main()
