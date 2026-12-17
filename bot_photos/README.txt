PulseChannel Bot Photo Pool
===========================

Drop 260+ photos or GIFs (.jpg, .jpeg, .png, .webp, .gif) into this folder anytime.

How it works:
- The bot activity engine scans this directory dynamically on every scheduled post run,
  so newly added photos are picked up automatically without restarting the server.
- Original files in this folder are NEVER deleted or modified by the bot engine.
- Whenever a bot publishes a photo post, a copy is placed into `backend/uploads/`
  with a unique UUID filename.
- If this folder contains no supported image/GIF files, bots automatically fall
  back to publishing text-only posts.
