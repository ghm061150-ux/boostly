# Deploying on your Ubuntu VPS, without touching the other bots

Everything below is written so this project never shares a name, port,
network, Python environment, or config file with anything already running
on the server. Docker is what makes that guarantee possible — this bot
gets its own container with its own filesystem and its own dependencies,
completely separate from however the other bots are run (Docker, pm2,
systemd, screen, whatever).

## 0. One-time check: is Docker already on the VPS?

```bash
docker --version && docker compose version
```

- If both print a version, skip to step 1.
- If not, install Docker (this only adds the Docker *engine* — it does not
  touch any existing bot, Python install, or nginx config):
  ```bash
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker $USER   # log out/in once after this
  ```

## 1. Put this project in its own folder

Pick a folder that isn't inside any other bot's directory, e.g.:

```bash
mkdir -p ~/boostly-giveaway
cd ~/boostly-giveaway
unzip /path/to/BoostlyAdsBot_giveaway.zip -d .
```

## 2. Pick a host port that's actually free

`docker-compose.yml` defaults to host port `8097` (bound to `127.0.0.1`
only — never exposed on the public interface, so it can't collide with
another bot's public port even by accident). Before relying on that
default, check nothing else on this VPS already uses it:

```bash
sudo ss -tlnp | grep 8097          # should print nothing
docker ps --format '{{.Names}}: {{.Ports}}'   # check other containers too
```

If `8097` is taken, open `docker-compose.yml` and change the `8097` on the
left of `"127.0.0.1:8097:8080"` to any other free port (the `8080` on the
right is internal to the container and never needs to change).

## 3. Configure

```bash
cp .env.example .env
nano .env   # fill in TELEGRAM_BOT_TOKEN at minimum
```

Everything else in `.env` is optional — see the comments in the file and
`GIVEAWAY_README.md` for what each one does (Stars/GRAM auto-detection,
automatic delivery, etc. all stay off until you set their variables).

## 4. Build and start

```bash
docker compose up -d --build
docker compose logs -f
```

Look for `Mini App web server listening on :8080` and
`Boostly Ads started with long polling`, with no Python traceback above
them. `Ctrl+C` stops following the logs without stopping the bot.

Useful commands, all scoped to this one container only:

```bash
docker compose ps                 # is it running?
docker compose restart            # restart just this bot
docker compose down               # stop just this bot (other bots untouched)
docker compose logs --tail 100    # last 100 log lines
```

## 5. Get an HTTPS URL for the Mini App

Telegram requires the Mini App URL to be `https://`. The cleanest way to
get one on a VPS *without* opening any firewall port and *without*
touching whatever nginx config the other bots use is a Cloudflare Tunnel —
it makes an outbound-only connection from the VPS to Cloudflare, so there
is nothing new to open or route on the server itself.

**Quick way (for testing today, URL changes if you restart it):**

```bash
curl -L --output cloudflared.deb https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb
sudo dpkg -i cloudflared.deb
cloudflared tunnel --url http://localhost:8097
```

It prints a `https://<random>.trycloudflare.com` URL — put that in
`MINIAPP_URL` in `.env`, then `docker compose restart`.

**Stable way (a real subdomain, needs a domain on Cloudflare):**

```bash
cloudflared tunnel login
cloudflared tunnel create boostly-giveaway
cloudflared tunnel route dns boostly-giveaway giveaway.yourdomain.com
cloudflared tunnel run --url http://localhost:8097 boostly-giveaway
```

Run that last command under its own `systemd` unit or inside a second,
separate `screen`/`tmux` session so it keeps running — it's a tunnel, not
part of this Docker Compose setup, and doesn't need to be.

## 6. Point BotFather at it

`/mybots` → this bot → **Bot Settings** → **Menu Button** → paste the
`https://...` URL from step 5.

## Why this doesn't affect the other bots

- Docker Compose here uses explicitly named resources
  (`boostly-giveaway-bot`, `boostly_giveaway_data`, `boostly_giveaway_net`)
  so it can't silently reuse or collide with another project's container,
  volume, or network name.
- The only port touched is the one you picked in step 2, bound to
  `127.0.0.1` — nothing changes on the VPS's public-facing ports.
- `pip install` for this bot's dependencies happens *inside* the container
  image, never in the VPS's system Python — the other bots' installed
  packages are untouched regardless of version conflicts.
- The Cloudflare Tunnel is a separate outbound-only process; it doesn't
  edit `/etc/nginx` or any other service's config.
