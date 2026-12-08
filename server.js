const express = require('express');
const rateLimit = require('express-rate-limit');
const { execFile, spawn } = require('child_process');
const path = require('path');

const app = express();
app.use(express.json());
app.use('/api', rateLimit({ windowMs: 60_000, max: 20 }));
app.use(express.static(path.join(__dirname, 'public')));

const FORMATS = {
  best: 'best[ext=mp4]/best',
  hd: 'best[height<=720][ext=mp4]/best[height<=720]/best',
  audio: 'bestaudio[ext=m4a]/bestaudio',
};

function validUrl(u) {
  try { return ['http:', 'https:'].includes(new URL(u).protocol); }
  catch { return false; }
}

// Read video details (title, thumbnail, etc.)
app.post('/api/info', (req, res) => {
  const { url } = req.body || {};
  if (!validUrl(url)) return res.status(400).json({ error: 'Please paste a valid link.' });

  execFile('yt-dlp', ['-J', '--no-playlist', '--no-warnings', '--', url],
    { timeout: 30000, maxBuffer: 20 * 1024 * 1024 },
    (err, stdout) => {
      if (err) return res.status(422).json({ error: 'Could not read that link. It may be private or unsupported.' });
      try {
        const i = JSON.parse(stdout);
        res.json({
          title: i.title, thumbnail: i.thumbnail, uploader: i.uploader,
          duration: i.duration, site: i.extractor_key,
        });
      } catch {
        res.status(500).json({ error: 'Something went wrong. Please try again.' });
      }
    });
});

// Stream the file straight to the visitor's browser
app.get('/api/download', (req, res) => {
  const { url, quality = 'best' } = req.query;
  if (!validUrl(url) || !FORMATS[quality]) return res.status(400).send('Bad request');

  const audio = quality === 'audio';
  res.setHeader('Content-Disposition', `attachment; filename="videograb-${Date.now()}.${audio ? 'm4a' : 'mp4'}"`);
  res.setHeader('Content-Type', audio ? 'audio/mp4' : 'video/mp4');

  const p = spawn('yt-dlp', ['-q', '--no-playlist', '-f', FORMATS[quality], '-o', '-', '--', url]);
  p.stdout.pipe(res);
  p.on('error', () => res.end());
  req.on('close', () => p.kill());
});

const PORT = process.env.PORT || 3000;
app.listen(PORT, () => console.log(`VideoGrab running on http://localhost:${PORT}`));
