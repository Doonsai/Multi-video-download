(() => {
  const $ = (id) => document.getElementById(id);

  const form = $("video-form");
  const urlInput = $("video-url");
  const infoBtn = $("info-button");
  const downloadBtn = $("download-button");
  const quality = $("quality");
  const statusEl = $("status");
  const thumb = $("thumbnail");
  const thumbPlaceholder = $("thumbnail-placeholder");
  const platformEl = $("video-platform");
  const titleEl = $("video-title");
  const metaEl = $("video-meta");
  const card = $("video-card"); // only exists in the alternate template

  let currentUrl = null;
  downloadBtn.disabled = true;

  function setStatus(msg, isError = false) {
    statusEl.textContent = msg || "";
    statusEl.classList.toggle("error", isError);
  }

  function formatDuration(sec) {
    if (!sec) return "";
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = Math.floor(sec % 60).toString().padStart(2, "0");
    return h ? `${h}:${m.toString().padStart(2, "0")}:${s}` : `${m}:${s}`;
  }

  async function post(path, payload) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    let data = {};
    try { data = await res.json(); } catch (_) {}
    if (!res.ok) {
      throw new Error(
        res.status === 429
          ? "Too many requests. Please wait a minute."
          : data.error || "Something went wrong."
      );
    }
    return data;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const url = urlInput.value.trim();
    if (!url) return;

    infoBtn.disabled = true;
    downloadBtn.disabled = true;
    setStatus("Reading link…");

    try {
      const info = await post("/api/info", { url });
      currentUrl = url;

      platformEl.textContent = info.site || "Video";
      titleEl.textContent = info.title || "Untitled video";
      metaEl.textContent = [info.uploader, formatDuration(info.duration)]
        .filter(Boolean)
        .join(" • ");

      if (info.thumbnail) {
        thumb.src = info.thumbnail;
        thumb.referrerPolicy = "no-referrer";
        thumb.hidden = false;
        thumbPlaceholder.hidden = true;
      } else {
        thumb.hidden = true;
        thumbPlaceholder.hidden = false;
      }

      if (card) card.hidden = false;
      downloadBtn.disabled = false;
      setStatus("Ready. Choose a quality and press Download.");
    } catch (err) {
      currentUrl = null;
      setStatus(err.message, true);
    } finally {
      infoBtn.disabled = false;
    }
  });

  downloadBtn.addEventListener("click", async () => {
    if (!currentUrl) return;

    downloadBtn.disabled = true;
    infoBtn.disabled = true;
    setStatus("Preparing your file. This can take a little while…");

    try {
      const { download_url } = await post("/api/prepare", {
        url: currentUrl,
        quality: quality.value,
      });
      const a = document.createElement("a");
      a.href = download_url;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setStatus("Your download has started.");
    } catch (err) {
      setStatus(err.message, true);
    } finally {
      downloadBtn.disabled = false;
      infoBtn.disabled = false;
    }
  });
})();
