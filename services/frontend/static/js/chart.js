/**
 * chart.js — NetOps Latency Waveform HTML5 Canvas Renderer
 * Lines: < 100 lines
 */

function drawLatencyChart(canvasId, points) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || !canvas.getContext) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;

  ctx.clearRect(0, 0, w, h);

  // Background Grid Lines
  ctx.strokeStyle = "rgba(148, 163, 184, 0.2)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(0, h * 0.25); ctx.lineTo(w, h * 0.25);
  ctx.moveTo(0, h * 0.5); ctx.lineTo(w, h * 0.5);
  ctx.moveTo(0, h * 0.75); ctx.lineTo(w, h * 0.75);
  ctx.stroke();

  // Draw smooth latency curve
  const minVal = 10;
  const maxVal = 15;
  const stepX = w / (points.length - 1);

  ctx.beginPath();
  points.forEach((val, i) => {
    const x = i * stepX;
    const y = h - ((val - minVal) / (maxVal - minVal)) * (h - 20) - 10;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });

  ctx.strokeStyle = "#2563eb";
  ctx.lineWidth = 2.5;
  ctx.stroke();

  // Gradient Fill under curve
  const grad = ctx.createLinearGradient(0, 0, 0, h);
  grad.addColorStop(0, "rgba(37, 99, 235, 0.2)");
  grad.addColorStop(1, "rgba(37, 99, 235, 0.0)");
  ctx.lineTo(w, h);
  ctx.lineTo(0, h);
  ctx.closePath();
  ctx.fillStyle = grad;
  ctx.fill();

  // Draw data point circles
  points.forEach((val, i) => {
    const x = i * stepX;
    const y = h - ((val - minVal) / (maxVal - minVal)) * (h - 20) - 10;
    ctx.beginPath();
    ctx.arc(x, y, 4, 0, Math.PI * 2);
    ctx.fillStyle = "#ffffff";
    ctx.fill();
    ctx.strokeStyle = "#2563eb";
    ctx.lineWidth = 2;
    ctx.stroke();
  });
}
