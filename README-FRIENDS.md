# Let friends draw with your pixelmon

`pixelmon-friends` puts a small password-protected page in front of your pixelmon. Friends open a link, type what
they want to see, and get pixel art back. They install nothing, and your computer does the drawing.

You stay in charge: **nothing is drawn until you click Draw, and nobody sees the picture until you click Send** (unless you switch on
auto-approve).

```
friend's browser ──https──> Tailscale Funnel ──> friends' page (port 8199) ──> pixelmon ──> your ComfyUI
                                                        ^
                                  you, on this computer: your desk (port 8198)
```

## Set it up

You need a working pixelmon (see [README.md](README.md)) and a free [Tailscale](https://tailscale.com/) account.
These steps are for Linux.

**1. Choose a password** of at least 12 characters:

```bash
bin/pixelmon-friends --new-password
```

**2. Start it**, and leave that terminal open:

```bash
bin/pixelmon-friends                  # renders on the server named "rtx"
bin/pixelmon-friends --server local   # or on this computer
```

`--server` takes the same names as `pixelmon --server`. Open <http://127.0.0.1:8198>: that's your desk.

**3. Install Tailscale** ([instructions](https://tailscale.com/download/linux)) and sign in. `--hostname` becomes the
first part of your link:

```bash
sudo tailscale up --hostname=pixelmon --accept-dns=false --operator=$USER
```

**4. Turn on the link:**

```bash
tailscale funnel --bg 8199
```

The first time, it prints a page where you allow Funnel for your account. Allow it (and HTTPS, if asked), then run the
command again. It answers with your link, like `https://pixelmon.YOUR-TAILNET.ts.net`.

> **Only ever share port 8199.** Port 8198 is your desk, and it has no password.

A brand-new link can take several minutes to start working. After that it stays the same.

## Invite a friend

Send this, with your own link:

> Want to try pixelmon without installing anything? https://pixelmon.YOUR-TAILNET.ts.net
> I'll send the password separately. Type what you want to see and hit "Ask for it". I approve each one by hand, so it
> might take a bit. Come back in the same browser to see your pictures.

Send the password in a separate message. Everyone uses the same one, but each browser sees only its own pictures.

Their page is a trimmed-down pixelmon-gui:

- **Pick a look:** cards with sample pictures. Clicking one sets everything. "Start here" has eight (Ink noir, Gothic
  painting, Game sprite and so on), then come pixelmon's own presets: retro looks, scenes and sprites, hand-tuned, textures.
- **Settings you can see:** every style with a sample, every palette with its colors, every dither with its pattern,
  sizes from 32×32 sprites to 4K, and 1 to 4 pictures at a time.
- **Change this one:** start again from one of their own pictures, a little or a lot.
- **Save as preset:** keep any finished picture as a preset. It draws the exact same picture again, here and in your
  pixelmon-gui.
- **Page your friend:** a little chat that beeps on your desk, and beeps back when you answer.
- **Fine tuning**, folded away: engine, LoRA, seed, steps, sampler, model, pixel shape, outlines and more.

Big art is painted at about 1024 pixels and then enlarged, so 4K is a bigger picture, not extra detail.

The painted looks use Juggernaut XL. Get it on the machine that draws with `./download-models.sh --juggernaut` (6.6 GB).
Klein needs `./download-models.sh --klein`.

## Your desk

Keep <http://127.0.0.1:8198> open. There are no notifications, but the number in the tab's title shows how many
requests need you.

| Button | What it does |
| --- | --- |
| **Draw** | makes the picture; only you see it |
| **Send** | shows the ticked pictures to the friend who asked; untick any you don't like first |
| **Redraw** | tries again |
| **Decline** | says no; your friend sees "Not this one, try another idea" |
| **Take back** | hides a picture you already sent |
| **Try again** | redraws one that failed |

**Auto-approve** is a switch at the top. While it's on, every request is drawn and sent by itself, and only a simple word
filter stands between a request and the picture. Switching it on also starts everything under Asking. It stays as you
left it after a restart.

**A card for each friend** shows whether they're here, what is being drawn, what they did lately, and their presets.
Every browser that signs in gets one, called "friend 1a2b" until you give it a **name** and a **preset folder**. The
folder appears in pixelmon-gui's Presets, where you can load, render or move what they saved. Give two browsers the same
folder and they share it. Friends can load and delete only presets made on their page, never yours.

**Pages** beep and show up in the card; type back underneath. Click the page once after opening it, or the browser keeps
it silent. Tick **Desktop pop-ups** to be told while you're in another window.

`gui/presets_sync.py export` leaves friends' presets out of the repo, unless you name their folder.

**Message for your friends** shows at the top of their page, within about 15 seconds. Empty it to take it away.

## Everyday jobs

| To do this | Run this |
| --- | --- |
| Change the password (signs everyone out, no restart needed) | `bin/pixelmon-friends --new-password` |
| Have a password made up for you | `bin/pixelmon-friends --new-password --random` |
| Turn the link off | `tailscale funnel --https=443 off` |
| Turn it back on | `tailscale funnel --bg 8199` |
| Find your link or password again | `pixelmon-friends` prints both when it starts; the link is also at the top of your desk |
| See what is shared | `tailscale funnel status` |
| Stop the page | Ctrl-C in its terminal |

**After a reboot** the link comes back by itself, but you start `bin/pixelmon-friends` again yourself. Requests and
pictures are saved, and anything that was half drawn goes back to your desk.

Everything is kept in `~/pixelmon-friends/`, one folder per request. Set `PIXELMON_FRIENDS_DIR` to put it elsewhere.

## What keeps it safe

- Both pages listen only on this computer. The friends' page gets out only through the link you turn on.
- Friends never reach the full pixelmon GUI, ComfyUI or your files, only the settings above, each checked against a list or a range.
- Eight wrong passwords lock that visitor out for about 10 minutes. 100 wrong ones from everybody together pause all
  new sign-ins.
- Each friend can have 3 requests open at once, with 40 open in total, 300 pictures a day, and 4 minutes to draw each.
- The recipe pixelmon stores inside its pictures, including your render server's address, is removed from the copies
  friends get.
- The password is in `~/.config/pixelmon/friends-password`, readable only by you. It isn't in this repo.

Anyone with both the link and the password can ask for pictures. If either gets around, change the password.

## If something is wrong

| What you see | What to do |
| --- | --- |
| The link doesn't open, but it's brand new | Wait a few minutes; the address is still spreading |
| The link opens with an error instead of the page | `bin/pixelmon-friends` isn't running: start it |
| The link doesn't open at all | This computer is off or asleep, or the link is off: check `tailscale funnel status` |
| `no password yet` | Do step 1 |
| `Address already in use` | It's already running in another terminal |
| Pictures land under **Failed** | Check that ComfyUI is running. The reason is in that request's `log.txt` |
| A friend's pictures are gone | They're in another browser, cleared its cookies, or it's been over 30 days since they signed in |
