# Step 4: an always-up machine (free options)

NetworkChuck runs his agents on a paid Hostinger VPS (his video is sponsored). LifeOS works on any
machine, so here are the **free** ways to keep agents running when your laptop is shut. Check each
provider's current terms before you sign up; free tiers change.

| Option | Cost | Notes |
|---|---|---|
| An old PC or laptop at home | free | Install Linux, enable SSH, run `herdr` so sessions survive disconnects. Reach it from anywhere with Tailscale's free personal plan. |
| Oracle Cloud Always Free | free tier (card required for sign-up) | Ampere A1 Arm VM. Idle instances can be reclaimed, so keep something running. |
| GitHub Codespaces | free monthly hours | Not always-up (stops when idle), but great for burst work from a browser. |

Once you have the machine:

```bash
curl -fsSL https://raw.githubusercontent.com/Forrest-Jones/lifeos/main/install.sh | bash
lifeos herdr --yes        # step 3: agent panes that keep running after you disconnect
lifeos snapshot -m "fresh server"   # step 5
```

Copy your vault between machines with git: `cd ~/.lifeos && git remote add origin <your PRIVATE repo>`.
Never push `~/.lifeos` to a public repo if you put anything in `vault/private/`.
