# VideoGrab

A colorful video downloader site. The page (`public/index.html`) talks to a small Node server (`server.js`) that uses **yt-dlp** to read and download videos.

## Setup

1. Install [Node.js](https://nodejs.org) 18 or newer.
2. Install yt-dlp and ffmpeg:
   - Windows: `winget install yt-dlp ffmpeg`
   - macOS: `brew install yt-dlp ffmpeg`
   - Linux: `pip install -U yt-dlp` and `sudo apt install ffmpeg`
3. In this folder, run:
   ```
   npm install
   npm start
   ```
4. Open http://localhost:3000

## Notes

- Keep yt-dlp updated (`yt-dlp -U`). Platforms change often and old versions stop working.
- Which sources come without a watermark depends on what yt-dlp can fetch for each platform.
- Private videos and some login-only posts will not work.
- To put it online, deploy to a VPS or any host that lets you install yt-dlp (Render, Railway, DigitalOcean). Static-only hosts like Netlify or GitHub Pages cannot run the server.
- The server limits each visitor to 20 requests per minute. Adjust this in `server.js`.
- Only download content you own or have permission to save.
