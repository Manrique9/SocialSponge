# SocialSponge

This is our app for finding events, joining clubs and meeting new people at school.

## How to run it

Make sure Python is installed and open the project in VS Code.

### `python -m venv .venv`

Creates the virtual environment.

Activate it on Windows:

```
.\.venv\Scripts\Activate.ps1
```

On Mac or Linux:

```
source .venv/bin/activate
```

### Install everything

```
pip install -r backend/requirements.txt
pip install -r mobile/requirements.txt
```

### Start the backend

```
cd backend
python -m uvicorn app.main:app --reload
```

Keep this terminal running. You can see the API at http://127.0.0.1:8000/docs.

### Start the app

Open another terminal in the SocialSponge folder and activate the virtual environment again.

```
cd mobile
python main.py
```

The app should pop up in its own window.

## Test accounts

- cody@my.unt.edu
- david@my.unt.edu
- conrad@my.unt.edu
- kevin@my.unt.edu

The password for all four is `unt123`.

Admin: `admin@socialsponge.app` / `admin12345`

These are just for local testing. If you make a new account, the password needs to be at least 8 characters.

## Tests

Run `pytest` in the backend folder.

Run `pytest tests` in the mobile folder to test the screens.

## Building for phones

From the mobile folder, run `flet build apk` for Android or `flet build ipa` for iOS (needs a Mac with Xcode).

## Stuff we still need to work on

- Maps if more people start using the app
- Real payments
- Push notifications
- Other languages
- Sending password reset codes by email
- Testing on phones

We use SQLite for local testing. If you're using an old database, the test accounts might not be updated. Back it up before starting with a new one.
