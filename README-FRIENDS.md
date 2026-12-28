# Let friends draw with your pixelmon

`pixelmon-friends` puts a small password-protected page in front of your pixelmon. Friends open a link, type what
they want to see, and get pixel art back. They install nothing, and your computer does the drawing.

You stay in charge: **nothing is drawn until you click Draw, and nobody sees the picture until you click Send.**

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

Friends pick a starting point, then change whatever they like:

| Start from | What it makes |
| --- | --- |
| **Ink noir** | Mignola-style ink art in 4K, INK colors, four takes |
| **Gothic painting** | dark painted art in 4K, four takes |
| **Digital art** | a clean illustration in 4K, no set style, two takes |
| **Game sprite** | a 128×128 sprite, two takes |
| **VGA scene** | a 640×360 scene in VGA colors, two takes |

| Choice | Options |
| --- | --- |
| **Kind** | digital art (smooth, big) or pixel art |
| **How many** | 1 to 4 takes of the same idea |
| **Size** | art: 1024×1024 up to 4K, wide, tall, phone and poster. Pixel art: 32×32 up to 640×360 |
| **Style** | Mignola, painterly, horror and more for art; game looks such as Game Boy, 16-bit or Zelda for pixel art |
| **Colors** | every pixelmon palette, or the picture's own. For art, **Color pull** sets how strongly |
| **Engine** | Klein (write a sentence) or SDXL (phrases, weights like `(red hat:1.3)`, and things to leave out) |
| **More options** | framing, seed, and how strictly SDXL follows the words |

Big art is painted at about 1024 pixels and then enlarged, so 4K is a bigger picture, not extra detail.

Digital art with the SDXL engine uses Juggernaut XL. Get it on the machine that draws with
`./download-models.sh --juggernaut` (6.6 GB). Klein needs `./download-models.sh --klein`.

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

Don't want to check each one? `bin/pixelmon-friends --auto` draws and sends everything straight away. Only a simple
word filter then stands between a request and the picture.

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
- Friends never reach the full pixelmon GUI, ComfyUI or your files, only the choices above.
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
