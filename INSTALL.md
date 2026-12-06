# Install guide for beginners

No coding experience needed. This takes about 10 minutes. Windows steps are first; Mac and Linux notes are at the end.

## Option A: just look at the results (no install at all)
1. Go to the repository page on GitHub.
2. Click the green **Code** button, then **Download ZIP**.
3. Unzip the folder anywhere.
4. Open the `screener` folder and double-click **`lookup.html`** (fast search by ticker) or **`dashboard.html`** (full table).
   They open in your normal web browser and need no internet and no Python.

The data inside is a snapshot from the date shown at the top of the page. To refresh it, use Option B.

## Option B: run it yourself and refresh the data

### Step 1. Install Python (once)
1. Go to https://www.python.org/downloads/ and download Python 3.10 or newer.
2. Run the installer. **Tick "Add python.exe to PATH"** at the bottom of the first screen, then click Install Now.
3. Check it worked: press the Windows key, type `cmd`, press Enter, then type `python --version` and press Enter.
   You should see a version number such as `Python 3.12.x`.

### Step 2. Get the files (once)
Download and unzip as in Option A (or `git clone` if you know Git). Remember where the folder is, for example
`C:\Users\you\Downloads\shariah-us-stock-screener`.

### Step 3. Open a terminal inside the folder
In File Explorer open the folder, click the address bar, type `cmd` and press Enter. A black window opens in that folder.

### Step 4. Install the add-ons (once)
```
python -m pip install -r requirements.txt
```

### Step 5. Tell the SEC who you are (once per window)
The SEC asks every automated user to identify themselves with a contact email. Use your own:
```
set SEC_USER_AGENT=MyScreener you@example.com
```
(If you close the window, run this line again before Step 6.)

### Step 6. Run the screener
Quick refresh of prices and the screen (a few minutes):
```
python screener\scripts\run_all.py
```
Full rebuild: new stock list plus fresh SEC filings (30 to 90 minutes, can run while you do something else):
```
python screener\scripts\run_all.py --full
```
When it finishes, `screener\dashboard.html` and `screener\lookup.html` are rebuilt. Open them in your browser.

### Step 7 (optional). The website cross-check
Double-click `multicheck\Start Multi-Check.bat`, or run `python multicheck\server.py`. Your browser opens
http://127.0.0.1:8765. Type a ticker and press Enter. Keep the black window open while you use it; press Ctrl+C to stop.

## Mac and Linux
Install Python 3 (Mac: `brew install python` or the python.org installer). Use `python3` instead of `python`, forward
slashes in paths, and `export SEC_USER_AGENT="MyScreener you@example.com"` instead of `set`. The `.bat` files are
Windows-only: run `python3 multicheck/server.py` instead.

## If something goes wrong
| What you see | What to do |
|---|---|
| `'python' is not recognized` | Python is not on PATH. Reinstall and tick "Add python.exe to PATH". |
| `No module named pandas` (or requests, yfinance) | Run Step 4 again. |
| `Too Many Requests` or `rate limited` | Yahoo or Nasdaq.com is throttling you. Wait 15 minutes and run again. It retries by itself, so a few messages are normal. |
| SEC errors such as 403 | Step 5 is missing or the email is not set. |
| A website shows `Not covered` in the cross-check | That site changed its page layout. See `CONSIDERATIONS.md`. |
| Page looks empty | Open the file from the folder you unzipped, not from inside the ZIP. |
