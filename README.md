# speedtest

A small Docker container for a UGREEN NAS. It runs 10 internet speed tests one
after another with the official Ookla Speedtest CLI, then shows the average
download, upload, ping and jitter on a web page and in the container log.

## Install on a UGREEN NAS

Menu names can differ slightly between UGOS versions.

1. Download this repository as a ZIP and extract it into a folder on the NAS,
   for example `docker/speedtest`. `docker-compose.yml`, `Dockerfile`, `app.py`
   and `index.html` must sit directly in that folder.
2. Open the **Docker** app, go to **Project** and create a project named
   `speedtest`. Choose that folder as the storage path and use its
   `docker-compose.yml`.
3. Deploy. The first build needs internet access.
4. Open `http://<your-NAS-IP>:8765`.

Or over SSH, from inside the folder: `sudo docker compose up -d --build`

## Use

Ten tests start whenever the container starts, including after a NAS reboot.
Press **Run 10 tests** to go again. Results are kept until the next batch or
restart. A failed test is listed but left out of the average.

## Settings

Edit these in `docker-compose.yml`, then redeploy the project.

| Setting | Default | Meaning |
|---|---|---|
| `RUNS` | `10` | Tests per batch |
| `PAUSE_SECONDS` | `5` | Wait between tests |
| `RUN_ON_START` | `true` | `false` runs only when you press the button |
| `SERVER_ID` | empty | Always use one speedtest.net server; empty picks automatically |
| port `8765` | | Change the left-hand number if the port is taken |

## Good to know

- Each test transfers a lot of data on a fast line, so take care with a data cap.
- Results cannot exceed the speed of the NAS's network port.
- The page has no password. Keep it on your home network.
- Running it accepts Ookla's licence, which covers personal, non-commercial use.

## Tests

`python3 -m unittest discover -s tests`
