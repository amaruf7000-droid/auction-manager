# Auction Manager

This repository builds a portable Windows `.exe` using GitHub Actions.

## Output

- `Auction Manager.exe`
- Runs directly on Windows without installing Python
- Saves auction data locally in an `auction_data` folder beside the app

## How to build the EXE

1. Create a new GitHub repository.
2. Upload every file and folder from this project into the repository.
3. Open the repository's **Actions** tab.
4. Click **Build Windows EXE**.
5. Click **Run workflow**.
6. Click the green **Run workflow** button again.
7. Wait until the build finishes with a green checkmark.
8. Open the completed workflow run.
9. Scroll down to **Artifacts**.
10. Download **Auction-Manager-Windows-Portable**.
11. Extract the downloaded ZIP.
12. Double-click `Auction Manager.exe`.

## Important

Windows may show a SmartScreen warning because the app is not code-signed. Choose **More info** → **Run anyway**.
