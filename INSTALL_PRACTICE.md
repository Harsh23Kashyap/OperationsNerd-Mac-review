# OperationsNerd practice starter, review prototype

This is a local practice setup, not a production installer.

- Linux x86_64: actual fresh-helper install, app start, full practice workflow and stop/restart have been checked locally.
- macOS: the shell and data paths are prepared for Mac, but an actual Mac run has not happened. Do not call it Mac-verified.
- Windows: not yet tested. This shell entry point refuses Windows rather than guessing.
- No public release, deployment or outside tester handoff has been made.

## Start

Keep the complete app folder together. In a terminal opened in that folder, run:

```sh
sh start.sh
```

On the first run the script downloads the official uv helper if needed, obtains Python 3.12, creates a private Python environment, installs dependencies, starts a local database and waits for the app's own readiness response before opening the browser. The first install needs internet. It does not require Git or a preinstalled Python 3.12.

For this prototype, returning to the same app means running the same command again. Close the app with Control+C in its starter window. Closing the browser alone does not stop the app.

This is one starter command, not a signed desktop app or a proven double-click Mac installer. An experimental `Start OperationsNerd.command` file is included as the proposed Mac Finder entry point. Its shell forwarding is checked on Linux; Finder, Mac download permissions and actual macOS startup are not checked. Do not turn off system security protections to make it open. Download and extraction still precede setup.

## Practice only

The starter deliberately uses the local stub AI provider. It ignores inherited provider keys, external database URLs and project .env files for the child app. It does not call a paid model, send supplier orders, take payments, contact a carrier or create a hosted service.

Create a fictional practice account using invitation code `local-demo`, then a fictional business with the Toy store template. Do not reuse a password from another service.

The starter does not import or replace a previous manually created `.local` database. Existing data is left alone. It does not delete an incomplete Python environment or erase a failed setup. Stop and ask for help if it reports an error.

## Where records stay

- macOS, proposed: `~/Library/Application Support/OperationsNerd Practice`
- Linux: `${XDG_DATA_HOME:-~/.local/share}/operationsnerd-practice`

The `data` subfolder holds the local database and session information. Do not delete it to fix a form or a failed start. Setup and app logs are kept privately in the same practice folder. Do not share those files without checking them for private data.

## Verification options for a technical helper

```sh
sh start.sh --no-browser --verify-and-stop
```

This opens the app, checks that its per-run readiness response matches, then closes the test run without deleting saved data. It is a startup check, not the complete shop workflow.

The optional `--state /path/to/new-practice-folder` selects a separate private practice folder. A nonempty unrelated folder is refused. `--port 8878` chooses a preferred local port; a genuinely occupied port is skipped. A normal recently closed TCP connection should not change the browser origin.

## Source and changes

Based on `somadisingh/OperationsLogisticsNerd`, branch `logistics_integration`, commit `a8b950d32c7b4c0deb3467877a7adcb9ed03dc1b`.

Adds `start.sh`, `setup_and_run.py` and installer regression tests. The local launcher gains isolated-practice and persistent-data-folder options. The app skips dotenv in isolated practice and exposes a per-run local readiness response in that mode only. The normal configurable manual route is retained.

This source bundle is for review. The separate qualification note records test scope, an early restart defect that was fixed, and the remaining native Mac test gap.
