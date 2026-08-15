// UI Helper Component Functions

const VERDICT_MAP = [
  { min: 9.0, label: 'Exceptional',    color: '#a855f7', glow: 'rgba(168,85,247,0.35)', emoji: '🌟' },
  { min: 7.8, label: 'Post-Worthy',    color: '#10b981', glow: 'rgba(16,185,129,0.3)',  emoji: '✅' },
  { min: 6.5, label: 'Passable',       color: '#3b82f6', glow: 'rgba(59,130,246,0.3)',  emoji: '👍' },
  { min: 5.0, label: 'Forgettable',    color: '#f59e0b', glow: 'rgba(245,158,11,0.3)',  emoji: '😐' },
  { min: 3.5, label: 'Unflattering',   color: '#f97316', glow: 'rgba(249,115,22,0.3)',  emoji: '😬' },
  { min: 0.0, label: 'Don\'t Post This', color: '#ef4444', glow: 'rgba(239,68,68,0.3)', emoji: '❌' },
];

function getVerdict(score) {
  for (const v of VERDICT_MAP) {
    if (score >= v.min) return v;
  }
  return VERDICT_MAP[VERDICT_MAP.length - 1];
}

function getScoreBadgeClass(score) {
  if (score >= 7.8) return 'badge-high';
  if (score >= 5.0) return 'badge-mid';
  return 'badge-low';
}

function renderStars(score) {
  const filled = Math.round(score / 2);
  let html = '';
  for (let i = 1; i <= 5; i++) {
    html += `<span style="color:${i <= filled ? '#f59e0b' : 'rgba(255,255,255,0.15)'}; font-size:0.7rem;">★</span>`;
  }
  return html;
}

function scoreBarColor(score) {
  if (score >= 7.8) return 'linear-gradient(90deg,#10b981,#34d399)';
  if (score >= 6.5) return 'linear-gradient(90deg,#3b82f6,#60a5fa)';
  if (score >= 5.0) return 'linear-gradient(90deg,#f59e0b,#fbbf24)';
  if (score >= 3.5) return 'linear-gradient(90deg,#f97316,#fb923c)';
  return 'linear-gradient(90deg,#ef4444,#f87171)';
}

function renderPhotoCard(imageItem, evaluation) {
  const imageUrl = `/api/thumbnail?path=${encodeURIComponent(imageItem.file_path)}&size=360`;
  const isFailed = evaluation && evaluation.success === false;
  const score = (evaluation && !isFailed) ? evaluation.overall_rating : null;
  const hasScore = score !== null && score !== undefined;
  const verdict = hasScore ? getVerdict(score) : null;

  let scoreBadgeHtml = '';
  if (isFailed) {
    scoreBadgeHtml = `<div class="card-score-overlay" style="background:rgba(239,68,68,0.2); border-color:rgba(239,68,68,0.5);">
         <span style="font-size:0.8rem;font-weight:800;color:#f87171;">⚠️ Failed</span>
       </div>`;
  } else if (hasScore) {
    scoreBadgeHtml = `<div class="card-score-overlay" style="background:${verdict.color}20; border-color:${verdict.color}60;">
         <span style="font-size:1.3rem;font-weight:800;color:${verdict.color};">${score.toFixed(1)}</span>
         <span style="font-size:0.6rem;font-weight:700;color:${verdict.color};letter-spacing:1px;text-transform:uppercase;">${verdict.label}</span>
       </div>`;
  } else {
    scoreBadgeHtml = `<div class="card-score-overlay" style="background:rgba(100,116,139,0.15); border-color:rgba(100,116,139,0.3);">
         <span style="font-size:0.7rem;color:#9ca3af;font-weight:600;">Not Rated</span>
       </div>`;
  }

  const postReadyHtml = (evaluation && !isFailed && evaluation.is_post_ready)
    ? `<span class="card-badge-post">POST READY</span>`
    : (evaluation && !isFailed && !evaluation.is_post_ready && score !== null)
    ? `<span class="card-badge-post" style="background:rgba(239,68,68,0.85);">SKIP</span>`
    : '';

  const tech = (evaluation && !isFailed) ? evaluation.technical_breakdown : null;
  const attractScore = tech ? (tech.attractiveness_score || 0) : 0;
  const facialScore  = tech ? (tech.facial_clarity_score  || 0) : 0;
  const lightScore   = tech ? (tech.lighting_quality_score || 0) : 0;
  const compScore    = tech ? (tech.composition_score      || 0) : 0;

  const metricsHtml = isFailed ? `
    <div class="card-unrated-hint" style="color:#f87171; font-size:0.8rem;">⚠️ ${escapeHtml(evaluation.unbiased_summary || evaluation.error || 'Evaluation Failed')}</div>
  ` : hasScore ? `
    <div class="card-metrics">
      ${renderMiniMetric('Appeal', attractScore, 'linear-gradient(90deg,#ec4899,#8b5cf6)')}
      ${renderMiniMetric('Clarity', facialScore)}
      ${renderMiniMetric('Light', lightScore)}
      ${renderMiniMetric('Framing', compScore)}
    </div>
    <p class="card-summary-snippet">${escapeHtml(evaluation.unbiased_summary)}</p>
  ` : `<div class="card-unrated-hint">Click "Rate Photo" to get an honest evaluation</div>`;

  const safePath = encodeURIComponent(imageItem.file_path);
  const btnLabel = hasScore ? '⚡ Re-Rate' : '🔍 Rate Photo';

  return `
    <div class="photo-card" id="card-${md5(imageItem.file_path)}" onclick="window.appInstance.openModal('${safePath}')">
      <div class="card-image-wrap skeleton-loader">
        <img src="${imageUrl}" alt="${escapeHtml(imageItem.file_name)}" loading="lazy" onload="this.classList.add('img-loaded'); this.parentElement.classList.remove('skeleton-loader');" onerror="this.classList.add('img-error'); this.parentElement.classList.remove('skeleton-loader');">
        ${postReadyHtml}
        ${scoreBadgeHtml}
      </div>
      <div class="card-body">
        <div class="card-filename" title="${escapeHtml(imageItem.file_name)}">${escapeHtml(imageItem.file_name)}</div>
        ${metricsHtml}
        <button class="btn-card-analyze" onclick="event.stopPropagation(); window.appInstance.analyzeSinglePhoto('${safePath}')">
          <span>${btnLabel}</span>
        </button>
      </div>
    </div>
  `;
}

function renderMiniMetric(label, score, barColor) {
  const color = barColor || scoreBarColor(score);
  return `
    <div class="metric-row">
      <span>${label}</span>
      <span style="font-weight:700; color:${score>=7.8?'#10b981':score>=5.0?'#f59e0b':'#f87171'};">${score.toFixed(1)}</span>
      <div class="metric-bar-bg"><div class="metric-bar-fill" style="width:${score*10}%; background:${color};"></div></div>
    </div>`;
}

function renderLeaderboardRow(imageItem, evaluation, index) {
  const imageUrl = `/api/thumbnail?path=${encodeURIComponent(imageItem.file_path)}&size=160`;
  const score = evaluation ? evaluation.overall_rating : 0.0;
  const safePath = encodeURIComponent(imageItem.file_path);
  const tech = evaluation ? evaluation.technical_breakdown : {};
  const verdict = getVerdict(score);

  const rankMedal = index === 0 ? '🥇' : index === 1 ? '🥈' : index === 2 ? '🥉' : `#${index + 1}`;

  return `
    <tr onclick="window.appInstance.openModal('${safePath}')" style="cursor:pointer;">
      <td style="font-size:1.1rem; text-align:center;">${rankMedal}</td>
      <td>
        <div class="table-thumb-wrap skeleton-loader" style="width:52px; height:52px; border-radius:var(--radius-md); overflow:hidden;">
          <img src="${imageUrl}" class="table-thumb" alt="thumb" style="border: 2px solid ${verdict.color}40;" loading="lazy" onload="this.classList.add('img-loaded'); this.parentElement.classList.remove('skeleton-loader');" onerror="this.classList.add('img-error'); this.parentElement.classList.remove('skeleton-loader');">
        </div>
      </td>
      <td style="font-weight:600; max-width:140px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${escapeHtml(imageItem.file_name)}</td>
      <td>
        <div style="display:flex; align-items:center; gap:0.5rem;">
          <span style="font-size:1.2rem; font-weight:800; color:${verdict.color};">${score.toFixed(1)}</span>
          <span style="font-size:0.7rem; font-weight:700; color:${verdict.color}; background:${verdict.color}20; padding:0.15rem 0.4rem; border-radius:4px;">${verdict.label}</span>
        </div>
        <div>${renderStars(score)}</div>
      </td>
      <td><span style="color:${evaluation && evaluation.is_post_ready ? '#10b981' : '#ef4444'}; font-weight:700;">${evaluation && evaluation.is_post_ready ? '✅ Yes' : '❌ No'}</span></td>
      <td style="color:#f472b6; font-weight:700;">${(tech.attractiveness_score || 0).toFixed(1)}</td>
      <td>${(tech.facial_clarity_score || 0).toFixed(1)}</td>
      <td>${(tech.lighting_quality_score || 0).toFixed(1)}</td>
      <td>${(tech.composition_score || 0).toFixed(1)}</td>
      <td style="max-width:220px; font-size:0.8rem; color:#9ca3af; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;" title="${escapeHtml(evaluation ? evaluation.unbiased_summary : '')}">
        ${escapeHtml(evaluation ? evaluation.unbiased_summary : '')}
      </td>
    </tr>
  `;
}

function md5(str) {
  let hash1 = 5381;
  let hash2 = 0;
  for (let i = 0; i < str.length; i++) {
    const char = str.charCodeAt(i);
    hash1 = ((hash1 << 5) + hash1) ^ char;
    hash2 = (hash2 << 5) - hash2 + char;
    hash1 |= 0;
    hash2 |= 0;
  }
  return 'id' + Math.abs(hash1).toString(16) + Math.abs(hash2).toString(16);
}

function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}
