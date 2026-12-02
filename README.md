# The Lucid Journal

A Flask and SQLite publishing website with a public reading area, member accounts and an administrator dashboard. The original editorial design, fonts, colours and CSS are retained.

## Features
- Visitors can read published blogs without registering or logging in.
- Members can register, log in, publish blogs instantly, save drafts, and edit or delete only their own posts.
- Admin has a separate login and can manage all blogs, registered members and uploaded files.
- Admin dashboard shows blog, member and file counts.
- Optional cover images and PDF, DOC, DOCX or TXT attachments.
- Existing beige, mustard and soft-yellow editorial theme is retained.

## Run locally
1. Install Python 3.10 or newer.
2. Open a terminal in this folder.
3. Create and activate a virtual environment:
   - Windows: `py -m venv .venv` then `.venv\\Scripts\\activate`
   - macOS/Linux: `python3 -m venv .venv` then `source .venv/bin/activate`
4. Install packages: `pip install -r requirements.txt`
5. Start the website: `python app.py`
6. Open `http://127.0.0.1:5000`

## Member access
- Select **Register** to create a member account.
- Select **Member Login** to sign in.
- Members can publish immediately. Published blogs appear on the public homepage without admin approval.
- Members can edit or delete their own blogs only.

## Admin access
On a fresh database, the local default credentials are:
- Username: `admin`
- Password: `change-me-now`

Set `ADMIN_USERNAME`, `ADMIN_PASSWORD` and a strong random `SECRET_KEY` as environment variables before deploying. The initial admin account is created when the database is first initialized. If an admin record already exists in `database.db`, changing environment variables does not automatically change that existing account.

## Database and uploads
- `database.db` is created automatically on first run.
- Blog content and member accounts are stored in SQLite. Passwords are stored as secure password hashes.
- Uploaded files and cover images are stored in `static/uploads` and `static/covers`.
- Maximum upload size: 16 MB.

## Deployment note
Use a production WSGI server, HTTPS, a strong secret key and strong admin credentials. Do not run Flask's debug server in production. Ensure the deployment platform has persistent storage for `database.db` and uploaded files, or configure external persistent storage; otherwise they may be lost during redeployment or instance replacement.
