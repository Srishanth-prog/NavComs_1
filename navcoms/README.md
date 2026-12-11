# NavComs

## Run it (Windows, macOS or Linux)
1. Install Python 3 from python.org (Windows: tick "Add Python to PATH").
2. Unzip, open a terminal inside the `navcoms` folder.
3. `python -m pip install flask`
4. `python run.py` (use `python3` on macOS/Linux)
5. Open http://127.0.0.1:5000 and allow location. Internet is needed for maps.

## Logins (demo only)
| Role | Page | Email | Password |
|---|---|---|---|
| User | /login | student@navcoms.local | Student@123 |
| Admin | /admin/login | admin@navcoms.local | Admin@123 |

To demo chat, use a normal window and a private window with two different users.

## Check these on your laptop (not tested against live services)
- [ ] Map appears, with your location
- [ ] Search a destination, then Calculate route
- [ ] Click each of a few Nearby services
- [ ] Join route chat
- [ ] SOS, then Open email to contacts (needs a mail app set up)

## Folders
- `navcoms/` Python server: auth, community (chat, alerts), sos, maps, db, config
- `templates/` pages, `static/` JavaScript and CSS
- `tests/` run with `python -m pip install pytest` then `python -m pytest`

## Limits
- Runs on this computer only; share links do not work for other people.
- NavComs sends no email itself and never contacts police. You press Send.
- No live traffic, turn-by-turn directions or automatic rerouting. No profile pictures.
- Contacts are not verified. Chat refreshes every 3 seconds.
- Free map services can be slow or busy; retry after a minute.

## Troubleshooting
- `python` not found: try `py run.py` (Windows) or reinstall with PATH ticked.
- No location: allow it in browser and system settings, or use the demo location.
- Start fresh: stop the server and delete the `data` folder.
