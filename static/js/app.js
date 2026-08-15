// Core Application Logic & State Controller

class PhotoRaterApp {
  constructor() {
    this.state = {
      folderPath: '',
      images: [], // List of ImageItem objects
      evaluations: {}, // Keyed by file_path -> PhotoEvaluationResult
      isProcessing: false,
      isPaused: false,
      queueIndex: 0,
      
      // Control options
      selectedModel: 'gemma4:latest',
      targetCue: '',
      maxDimension: 1024,
      
      // Filters
      minRating: 0.0,
      postReadyOnly: false,
      sortBy: 'score-desc',
      searchQuery: '',
      
      // Active view tab
      activeTab: 'dashboard',

      // Pagination state
      dashboardPage: 1,
      dashboardPageSize: 48,
      queuePage: 1,
      queuePageSize: 48,
      leaderboardPage: 1,
      leaderboardPageSize: 48,
    };

    this.init();
  }

  async init() {
    this.setupEventListeners();
    await this.checkHealth();
  }

  setupEventListeners() {
    // Range slider updates
    const maxDimSlider = document.getElementById('max-dim-slider');
    if (maxDimSlider) {
      maxDimSlider.addEventListener('input', (e) => {
        this.state.maxDimension = parseInt(e.target.value, 10);
        document.getElementById('max-dim-val').innerText = `${e.target.value}px`;
      });
    }

    const minRatingSlider = document.getElementById('min-rating-slider');
    if (minRatingSlider) {
      minRatingSlider.addEventListener('input', (e) => {
        this.state.minRating = parseFloat(e.target.value);
        document.getElementById('min-rating-val').innerText = this.state.minRating.toFixed(1);
        this.state.dashboardPage = 1;
        this.renderDashboard();
      });
    }

    // Model selection
    const modelSelect = document.getElementById('model-select');
    if (modelSelect) {
      modelSelect.addEventListener('change', (e) => {
        this.state.selectedModel = e.target.value;
      });
    }

    // Target cue input
    const targetCueInput = document.getElementById('target-cue-input');
    if (targetCueInput) {
      targetCueInput.addEventListener('input', (e) => {
        this.state.targetCue = e.target.value;
      });
    }

    // Post-ready checkbox
    const postReadyCheck = document.getElementById('post-ready-check');
    if (postReadyCheck) {
      postReadyCheck.addEventListener('change', (e) => {
        this.state.postReadyOnly = e.target.checked;
        this.state.dashboardPage = 1;
        this.renderDashboard();
      });
    }

    // Sort select
    const sortSelect = document.getElementById('sort-select');
    if (sortSelect) {
      sortSelect.addEventListener('change', (e) => {
        this.state.sortBy = e.target.value;
        this.state.dashboardPage = 1;
        this.renderDashboard();
      });
    }

    // Search input
    const searchInput = document.getElementById('search-input');
    if (searchInput) {
      searchInput.addEventListener('input', (e) => {
        this.state.searchQuery = e.target.value.toLowerCase();
        this.state.dashboardPage = 1;
        this.renderDashboard();
      });
    }

    // The native picker listener has been replaced by triggerNativeFolderPicker() via backend
  }

  async triggerNativeFolderPicker() {
    try {
      const btn = document.querySelector('.scanner-browse-btn');
      if (btn) {
        btn.disabled = true;
        btn.innerText = '⏳';
      }

      const res = await fetch('/api/pick-folder-native');
      const data = await res.json();
      
      if (data.success && data.folder_path) {
        document.getElementById('folder-path-input').value = data.folder_path;
        this.handleScanFolder();
      } else if (data.error && data.error !== 'No folder selected') {
        console.error('Error picking folder:', data.error);
      }
    } catch (err) {
      console.error('Failed to trigger native folder picker:', err);
    } finally {
      const btn = document.querySelector('.scanner-browse-btn');
      if (btn) {
        btn.disabled = false;
        btn.innerText = '📂';
      }
    }
  }

  async openFolderBrowserModal() {
    const currentInput = document.getElementById('folder-path-input').value.trim();
    const modal = document.getElementById('folder-picker-modal');
    modal.classList.add('active');
    await this.fetchDirectoryBrowser(currentInput || '');
  }

  closeFolderBrowserModal() {
    document.getElementById('folder-picker-modal').classList.remove('active');
  }

  browseEncodedPath(encodedPath) {
    const rawPath = decodeURIComponent(encodedPath);
    this.fetchDirectoryBrowser(rawPath);
  }

  async fetchDirectoryBrowser(targetPath) {
    const dirListEl = document.getElementById('picker-dir-list');
    const pathInputEl = document.getElementById('picker-current-path');
    const drivesRowEl = document.getElementById('picker-drives-row');
    const upBtn = document.getElementById('picker-up-btn');

    dirListEl.innerHTML = `<div class="empty-state" style="padding:1rem;">Loading directories...</div>`;

    try {
      const res = await fetch('/api/browse-directory', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ current_path: targetPath }),
      });
      const data = await res.json();

      if (data.success) {
        this.state.pickerCurrentPath = data.current_path;
        this.state.pickerParentPath = data.parent_path;
        pathInputEl.value = data.current_path;
        upBtn.disabled = !data.parent_path;

        // Render Drives
        if (data.drives && data.drives.length > 0) {
          drivesRowEl.innerHTML = data.drives.map(drive => {
            const encDrive = encodeURIComponent(drive);
            const isActive = data.current_path.toUpperCase().startsWith(drive.substring(0, 2).toUpperCase());
            return `<button type="button" class="drive-pill ${isActive ? 'active' : ''}" onclick="window.appInstance.browseEncodedPath('${encDrive}')">
              💾 ${drive}
            </button>`;
          }).join('');
        }

        // Render directories list
        if (data.directories && data.directories.length > 0) {
          dirListEl.innerHTML = data.directories.map(dir => {
            const encPath = encodeURIComponent(dir.path);
            return `
              <div class="picker-dir-item"
                onclick="window.appInstance.browseEncodedPath('${encPath}')"
                ondblclick="window.appInstance.selectEncodedFolderFromPicker('${encPath}')"
                title="Single-click to open · Double-click to select">
                <span style="display:flex; align-items:center; gap:0.5rem; font-weight:600;">
                  <span>📁</span>
                  <span>${escapeHtml(dir.name)}</span>
                </span>
                <span style="font-size:0.75rem; color:var(--text-dim);">${dir.has_subdirs ? '▶' : ''}</span>
              </div>
            `;
          }).join('');
        } else {
          dirListEl.innerHTML = `<div class="empty-state" style="padding:1.5rem;">No subdirectories here.<br><span style="color:var(--text-muted); font-size:0.8rem;">Click <strong>Select This Folder</strong> below to use the current path.</span></div>`;
        }
      } else {
        dirListEl.innerHTML = `<div class="empty-state" style="color:#f87171; padding:1rem;">Error: ${data.error}</div>`;
      }
    } catch (err) {
      dirListEl.innerHTML = `<div class="empty-state" style="color:#f87171; padding:1rem;">Failed to browse directory: ${err.message}</div>`;
    }
  }

  async navigateFolderBrowserUp() {
    if (this.state.pickerParentPath) {
      await this.fetchDirectoryBrowser(this.state.pickerParentPath);
    }
  }

  selectCurrentFolderFromPicker() {
    if (this.state.pickerCurrentPath) {
      document.getElementById('folder-path-input').value = this.state.pickerCurrentPath;
      this.closeFolderBrowserModal();
      this.handleScanFolder();
    }
  }

  selectEncodedFolderFromPicker(encodedPath) {
    const path = decodeURIComponent(encodedPath);
    document.getElementById('folder-path-input').value = path;
    this.state.pickerCurrentPath = path;
    this.closeFolderBrowserModal();
    this.handleScanFolder();
  }

  async checkHealth() {
    const statusDot = document.getElementById('status-dot');
    const statusText = document.getElementById('status-text');
    const modelSelect = document.getElementById('model-select');

    try {
      const res = await fetch('/api/health');
      const data = await res.json();

      if (data.ollama_connected) {
        statusDot.className = 'status-dot online';
        statusText.innerText = `Ollama Online (${data.available_models.length} models)`;

        if (data.available_models && data.available_models.length > 0) {
          modelSelect.innerHTML = '';
          data.available_models.forEach(model => {
            const opt = document.createElement('option');
            opt.value = model;
            opt.innerText = model;
            if (model === data.recommended_model) {
              opt.selected = true;
              this.state.selectedModel = model;
            }
            modelSelect.appendChild(opt);
          });
        }
      } else {
        statusDot.className = 'status-dot offline';
        statusText.innerText = 'Ollama Offline (Start ollama serve)';
      }
    } catch (err) {
      statusDot.className = 'status-dot offline';
      statusText.innerText = 'Ollama Disconnected';
    }
  }

  async handleScanFolder() {
    const input = document.getElementById('folder-path-input');
    const folderPath = input.value.trim();
    if (!folderPath) return;

    const statusMsg = document.getElementById('folder-status-msg');
    const countBadge = document.getElementById('folder-count-badge');
    const scanBtn = document.getElementById('scan-folder-btn');

    scanBtn.disabled = true;
    statusMsg.innerText = 'Scanning local directory...';

    try {
      const res = await fetch('/api/scan-folder', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ folder_path: folderPath }),
      });

      const data = await res.json();

      if (data.success) {
        this.state.folderPath = data.folder_path;
        this.state.images = data.images || [];
        this.state.evaluations = data.existing_evaluations || {};
        this.state.queueIndex = 0;
        this.state.dashboardPage = 1;
        this.state.queuePage = 1;
        this.state.leaderboardPage = 1;

        const evaluatedCount = Object.keys(this.state.evaluations).length;
        statusMsg.innerText = `Scanned: ${data.folder_path}`;
        countBadge.innerText = `${data.total_images} photos (${evaluatedCount} rated in DB)`;

        this.renderDashboard();
        this.renderQueue();
        this.renderLeaderboard();
      } else {
        statusMsg.innerText = `Error: ${data.error}`;
        countBadge.innerText = '0 photos loaded';
      }
    } catch (err) {
      statusMsg.innerText = `Error scanning folder: ${err.message}`;
    } finally {
      scanBtn.disabled = false;
    }
  }

  switchTab(tabName) {
    this.state.activeTab = tabName;
    
    document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(view => view.classList.remove('active'));

    document.getElementById(`tab-${tabName}-btn`).classList.add('active');
    document.getElementById(`view-${tabName}`).classList.add('active');

    if (tabName === 'dashboard') this.renderDashboard();
    if (tabName === 'queue') this.renderQueue();
    if (tabName === 'leaderboard') this.renderLeaderboard();
  }

  async startBatchAnalysis() {
    if (this.state.images.length === 0) {
      alert('Please scan a local photo folder first.');
      return;
    }

    this.state.isProcessing = true;
    this.state.isPaused = false;
    
    document.getElementById('start-batch-btn').disabled = true;
    document.getElementById('pause-batch-btn').disabled = false;
    document.getElementById('pause-batch-btn').innerText = '⏸ Pause';

    this.switchTab('queue');

    while (this.state.queueIndex < this.state.images.length) {
      if (!this.state.isProcessing) break;

      while (this.state.isPaused) {
        await new Promise(r => setTimeout(r, 500));
        if (!this.state.isProcessing) break;
      }

      const item = this.state.images[this.state.queueIndex];
      this.updateQueueProgress(`Analyzing (${this.state.queueIndex + 1}/${this.state.images.length}): ${item.file_name}`);

      try {
        const res = await fetch('/api/analyze-single', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            file_path: item.file_path,
            target_cue: this.state.targetCue,
            model_name: this.state.selectedModel,
            max_dimension: this.state.maxDimension,
          }),
        });

        const evalResult = await res.json();
        this.state.evaluations[item.file_path] = evalResult;

      } catch (err) {
        console.error(`Error evaluating ${item.file_name}:`, err);
      }

      this.state.queueIndex++;
      this.updateQueueProgress();
      this._scheduleDebouncedBatchRender();
    }

    if (this._batchRenderTimer) {
      clearTimeout(this._batchRenderTimer);
      this._batchRenderTimer = null;
    }
    this._renderActiveTab();

    this.state.isProcessing = false;
    document.getElementById('start-batch-btn').disabled = false;
    document.getElementById('pause-batch-btn').disabled = true;
    this.updateQueueProgress('Batch processing complete!');
  }

  _scheduleDebouncedBatchRender() {
    if (this._batchRenderTimer) return;
    this._batchRenderTimer = setTimeout(() => {
      this._batchRenderTimer = null;
      this._renderActiveTab();
    }, 2500);
  }

  _renderActiveTab() {
    if (this.state.activeTab === 'dashboard') this.renderDashboard();
    if (this.state.activeTab === 'queue') this.renderQueue();
    if (this.state.activeTab === 'leaderboard') this.renderLeaderboard();
  }

  togglePauseBatch() {
    this.state.isPaused = !this.state.isPaused;
    const pauseBtn = document.getElementById('pause-batch-btn');
    if (this.state.isPaused) {
      pauseBtn.innerText = '▶ Resume';
      this.updateQueueProgress('Batch processing paused.');
    } else {
      pauseBtn.innerText = '⏸ Pause';
    }
  }

  updateQueueProgress(customText) {
    const total = this.state.images.length;
    const current = this.state.queueIndex;
    const pct = total > 0 ? Math.round((current / total) * 100) : 0;

    document.getElementById('batch-progress-fill').style.width = `${pct}%`;
    document.getElementById('batch-count-text').innerText = `${current} / ${total} Evaluated`;
    document.getElementById('batch-percentage-text').innerText = `${pct}%`;

    if (customText) {
      document.getElementById('queue-status-text').innerText = customText;
    }
  }

  renderPaginationControls(containerId, currentPage, totalItems, pageSize, onPageChangeName, onPageSizeChangeName) {
    const container = document.getElementById(containerId);
    if (!container) return;

    if (totalItems === 0) {
      container.innerHTML = '';
      return;
    }

    const totalPages = Math.ceil(totalItems / pageSize) || 1;
    const startIdx = (currentPage - 1) * pageSize + 1;
    const endIdx = Math.min(currentPage * pageSize, totalItems);

    container.innerHTML = `
      <div class="pagination-bar">
        <div class="pagination-info">
          Showing <strong>${startIdx}–${endIdx}</strong> of <strong>${totalItems}</strong> photos
        </div>
        <div class="pagination-controls">
          <button class="btn-secondary pagination-btn" ${currentPage <= 1 ? 'disabled' : ''} onclick="window.appInstance.${onPageChangeName}(${currentPage - 1})">
            ◀ Prev
          </button>
          <span class="pagination-page-indicator">Page ${currentPage} of ${totalPages}</span>
          <button class="btn-secondary pagination-btn" ${currentPage >= totalPages ? 'disabled' : ''} onclick="window.appInstance.${onPageChangeName}(${currentPage + 1})">
            Next ▶
          </button>
          <select class="select-input pagination-size-select" onchange="window.appInstance.${onPageSizeChangeName}(parseInt(this.value, 10))">
            <option value="24" ${pageSize === 24 ? 'selected' : ''}>24 / page</option>
            <option value="48" ${pageSize === 48 ? 'selected' : ''}>48 / page</option>
            <option value="96" ${pageSize === 96 ? 'selected' : ''}>96 / page</option>
          </select>
        </div>
      </div>
    `;
  }

  setDashboardPage(page) {
    this.state.dashboardPage = Math.max(1, page);
    this.renderDashboard();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  setDashboardPageSize(size) {
    this.state.dashboardPageSize = size;
    this.state.dashboardPage = 1;
    this.renderDashboard();
  }

  setQueuePage(page) {
    this.state.queuePage = Math.max(1, page);
    this.renderQueue();
  }

  setQueuePageSize(size) {
    this.state.queuePageSize = size;
    this.state.queuePage = 1;
    this.renderQueue();
  }

  setLeaderboardPage(page) {
    this.state.leaderboardPage = Math.max(1, page);
    this.renderLeaderboard();
  }

  setLeaderboardPageSize(size) {
    this.state.leaderboardPageSize = size;
    this.state.leaderboardPage = 1;
    this.renderLeaderboard();
  }

  renderQueue() {
    const container = document.getElementById('queue-cards-grid');
    if (!container) return;

    if (this.state.images.length === 0) {
      container.innerHTML = `<div class="empty-state"><p>No images scanned in folder.</p></div>`;
      this.renderPaginationControls('queue-pagination', 1, 0, this.state.queuePageSize, 'setQueuePage', 'setQueuePageSize');
      return;
    }

    const totalPages = Math.ceil(this.state.images.length / this.state.queuePageSize) || 1;
    if (this.state.queuePage > totalPages) {
      this.state.queuePage = totalPages;
    }

    const start = (this.state.queuePage - 1) * this.state.queuePageSize;
    const pageItems = this.state.images.slice(start, start + this.state.queuePageSize);

    container.innerHTML = pageItems.map(img => {
      const evalRes = this.state.evaluations[img.file_path];
      return renderPhotoCard(img, evalRes);
    }).join('');

    this.renderPaginationControls('queue-pagination', this.state.queuePage, this.state.images.length, this.state.queuePageSize, 'setQueuePage', 'setQueuePageSize');
  }

  getFilteredImages() {
    let list = this.state.images.map(img => ({
      item: img,
      eval: this.state.evaluations[img.file_path] || null
    }));

    // Filter by min rating (exclude failed evaluations)
    if (this.state.minRating > 0) {
      list = list.filter(x => x.eval && x.eval.success !== false && x.eval.overall_rating >= this.state.minRating);
    }

    // Filter by post ready
    if (this.state.postReadyOnly) {
      list = list.filter(x => x.eval && x.eval.success !== false && x.eval.is_post_ready);
    }

    // Filter by search query
    if (this.state.searchQuery) {
      const q = this.state.searchQuery;
      list = list.filter(x => {
        const nameMatch = x.item.file_name.toLowerCase().includes(q);
        const summaryMatch = x.eval && x.eval.unbiased_summary && x.eval.unbiased_summary.toLowerCase().includes(q);
        const errorMatch = x.eval && x.eval.error && x.eval.error.toLowerCase().includes(q);
        return nameMatch || summaryMatch || errorMatch;
      });
    }

    // Sort
    list.sort((a, b) => {
      const isFailedA = a.eval && a.eval.success === false;
      const isFailedB = b.eval && b.eval.success === false;
      if (isFailedA && !isFailedB) return 1;
      if (!isFailedA && isFailedB) return -1;

      const scoreA = a.eval ? a.eval.overall_rating : -1;
      const scoreB = b.eval ? b.eval.overall_rating : -1;

      switch (this.state.sortBy) {
        case 'score-desc': return scoreB - scoreA;
        case 'score-asc': return scoreA - scoreB;
        case 'attractiveness-desc':
          return ((b.eval?.technical_breakdown?.attractiveness_score) || 0) - ((a.eval?.technical_breakdown?.attractiveness_score) || 0);
        case 'facial-desc':
          return ((b.eval?.technical_breakdown?.facial_clarity_score) || 0) - ((a.eval?.technical_breakdown?.facial_clarity_score) || 0);
        case 'lighting-desc':
          return ((b.eval?.technical_breakdown?.lighting_quality_score) || 0) - ((a.eval?.technical_breakdown?.lighting_quality_score) || 0);
        case 'composition-desc':
          return ((b.eval?.technical_breakdown?.composition_score) || 0) - ((a.eval?.technical_breakdown?.composition_score) || 0);
        case 'filename-asc':
          return a.item.file_name.localeCompare(b.item.file_name);
        default:
          return scoreB - scoreA;
      }
    });

    return list;
  }

  renderDashboard() {
    const container = document.getElementById('cards-grid');
    if (!container) return;

    const filtered = this.getFilteredImages();

    if (filtered.length === 0) {
      container.innerHTML = `<div class="empty-state"><p>No photos match the current filters or folder is empty.</p></div>`;
      this.renderPaginationControls('dashboard-pagination', 1, 0, this.state.dashboardPageSize, 'setDashboardPage', 'setDashboardPageSize');
      return;
    }

    const totalPages = Math.ceil(filtered.length / this.state.dashboardPageSize) || 1;
    if (this.state.dashboardPage > totalPages) {
      this.state.dashboardPage = totalPages;
    }

    const start = (this.state.dashboardPage - 1) * this.state.dashboardPageSize;
    const pageItems = filtered.slice(start, start + this.state.dashboardPageSize);

    container.innerHTML = pageItems.map(x => renderPhotoCard(x.item, x.eval)).join('');
    this.renderPaginationControls('dashboard-pagination', this.state.dashboardPage, filtered.length, this.state.dashboardPageSize, 'setDashboardPage', 'setDashboardPageSize');
  }

  renderLeaderboard() {
    const tbody = document.getElementById('leaderboard-table-body');
    if (!tbody) return;

    const evaluatedList = this.state.images
      .map(img => ({ item: img, eval: this.state.evaluations[img.file_path] }))
      .filter(x => x.eval !== undefined && x.eval !== null && x.eval.success !== false);

    evaluatedList.sort((a, b) => b.eval.overall_rating - a.eval.overall_rating);

    if (evaluatedList.length === 0) {
      tbody.innerHTML = `<tr><td colspan="10" class="empty-state">No evaluated photos available yet. Run batch analysis to populate leaderboard.</td></tr>`;
      this.renderPaginationControls('leaderboard-pagination', 1, 0, this.state.leaderboardPageSize, 'setLeaderboardPage', 'setLeaderboardPageSize');
      return;
    }

    const totalPages = Math.ceil(evaluatedList.length / this.state.leaderboardPageSize) || 1;
    if (this.state.leaderboardPage > totalPages) {
      this.state.leaderboardPage = totalPages;
    }

    const start = (this.state.leaderboardPage - 1) * this.state.leaderboardPageSize;
    const pageItems = evaluatedList.slice(start, start + this.state.leaderboardPageSize);

    tbody.innerHTML = pageItems.map((x, idx) => renderLeaderboardRow(x.item, x.eval, start + idx)).join('');
    this.renderPaginationControls('leaderboard-pagination', this.state.leaderboardPage, evaluatedList.length, this.state.leaderboardPageSize, 'setLeaderboardPage', 'setLeaderboardPageSize');
  }

  openModal(encodedFilePath) {
    const filePath = decodeURIComponent(encodedFilePath);
    this.state.currentModalPath = filePath;
    const item = this.state.images.find(x => x.file_path === filePath);
    const evaluation = this.state.evaluations[filePath];

    if (!item) return;

    const modal = document.getElementById('detail-modal');
    const modalImg = document.getElementById('modal-img');
    const imgCol = document.querySelector('.modal-img-column');

    if (imgCol) imgCol.classList.add('img-loading');
    modalImg.style.opacity = '0';
    modalImg.onload = () => {
      if (imgCol) imgCol.classList.remove('img-loading');
      modalImg.style.opacity = '1';
    };
    modalImg.onerror = () => {
      if (imgCol) imgCol.classList.remove('img-loading');
      modalImg.style.opacity = '1';
    };
    modalImg.src = `/api/image?path=${encodeURIComponent(filePath)}`;
    document.getElementById('modal-filename').innerText = item.file_name;
    document.getElementById('modal-filepath').innerText = item.file_path;

    // Verdict strip
    const score = evaluation ? evaluation.overall_rating : null;
    const verdictStrip = document.getElementById('modal-verdict-strip');
    const verdictEmoji = document.getElementById('modal-verdict-emoji');
    const verdictLabel = document.getElementById('modal-verdict-label');
    const scoreLarge = document.getElementById('modal-score-large');

    if (score !== null && score !== undefined) {
      const v = getVerdict(score);
      verdictStrip.style.borderColor = v.color + '60';
      verdictStrip.style.background = v.color + '18';
      verdictEmoji.innerText = v.emoji;
      verdictLabel.innerText = v.label;
      verdictLabel.style.color = v.color;
      scoreLarge.innerText = score.toFixed(1);
      scoreLarge.style.color = v.color;
    } else {
      verdictStrip.style.borderColor = 'rgba(100,116,139,0.4)';
      verdictStrip.style.background = 'rgba(100,116,139,0.1)';
      verdictEmoji.innerText = '—';
      verdictLabel.innerText = 'Not Rated';
      verdictLabel.style.color = 'var(--text-muted)';
      scoreLarge.innerText = '—';
      scoreLarge.style.color = 'var(--text-muted)';
    }

    // Post-ready badge
    const postBadge = document.getElementById('modal-post-ready-badge');
    postBadge.style.display = evaluation && evaluation.is_post_ready ? 'inline-block' : 'none';

    // Main subject details
    document.getElementById('modal-main-subject-text').innerText =
      evaluation && evaluation.main_subject_details ? evaluation.main_subject_details : '—';

    // Target status
    const targetStatus = document.getElementById('modal-target-status');
    if (evaluation) {
      targetStatus.innerText = evaluation.contains_target_person
        ? '✅ Target subject identified & evaluated'
        : '⚠️ Target subject not detected in frame';
      targetStatus.style.color = evaluation.contains_target_person ? '#10b981' : '#f59e0b';
    } else {
      targetStatus.innerText = 'Awaiting evaluation';
      targetStatus.style.color = '#9ca3af';
    }

    // Subscores
    const tech = evaluation ? evaluation.technical_breakdown : {};
    const aScore = tech.attractiveness_score || 0;
    const fScore = tech.facial_clarity_score  || 0;
    const lScore = tech.lighting_quality_score || 0;
    const cScore = tech.composition_score      || 0;

    const setBar = (valId, barId, val, color) => {
      const el = document.getElementById(valId);
      const bar = document.getElementById(barId);
      if (el) el.innerText = evaluation ? `${val.toFixed(1)} / 10` : '—';
      if (el && evaluation) el.style.color = val >= 7.8 ? '#10b981' : val >= 5.0 ? '#f59e0b' : '#f87171';
      if (bar) bar.style.width = evaluation ? `${val * 10}%` : '0%';
      if (bar && color) bar.style.background = color;
    };

    setBar('modal-attractiveness-val', 'modal-attractiveness-bar', aScore, 'linear-gradient(90deg,#ec4899,#8b5cf6)');
    setBar('modal-facial-val',         'modal-facial-bar',         fScore, scoreBarColor(fScore));
    setBar('modal-lighting-val',       'modal-lighting-bar',       lScore, scoreBarColor(lScore));
    setBar('modal-comp-val',           'modal-comp-bar',           cScore, scoreBarColor(cScore));

    // Flaws list
    const flawsList = document.getElementById('modal-flaws-list');
    const flaws = tech.key_technical_flaws || [];
    if (evaluation && flaws.length > 0) {
      flawsList.innerHTML = flaws.map(fl => `<li>${escapeHtml(fl)}</li>`).join('');
    } else if (evaluation) {
      flawsList.innerHTML = `<li style="color:var(--text-muted);">No significant flaws noted.</li>`;
    } else {
      flawsList.innerHTML = `<li style="color:var(--text-dim);">Awaiting evaluation…</li>`;
    }

    // Summary & Improvements
    document.getElementById('modal-summary-text').innerText =
      evaluation ? evaluation.unbiased_summary : 'This photo has not been rated yet.';
    document.getElementById('modal-improvements-text').innerText =
      evaluation ? evaluation.actionable_improvements : 'Click "Rate / Re-Rate Photo" above to evaluate.';

    modal.classList.add('active');
  }

  async analyzeSinglePhoto(encodedFilePath) {
    const filePath = decodeURIComponent(encodedFilePath);
    let item = this.state.images.find(x => x.file_path === filePath || x.file_path.toLowerCase() === filePath.toLowerCase());
    if (!item) {
      const fileName = filePath.split(/[/\\]/).pop() || 'Photo';
      item = { file_path: filePath, file_name: fileName, file_size_bytes: 0, modified_time: '' };
    }

    console.log(`[PhotoRater] Analyzing photo: ${filePath}`);

    // Show card loading overlay
    const cardId = 'card-' + md5(filePath);
    const cardEl = document.getElementById(cardId);
    let overlay = null;

    if (cardEl) {
      overlay = document.createElement('div');
      overlay.className = 'card-loading-overlay';
      overlay.innerHTML = '<div class="spinner"></div><span>Evaluating photo...</span>';
      cardEl.appendChild(overlay);
    }

    try {
      const res = await fetch('/api/analyze-single', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          file_path: item.file_path,
          target_cue: this.state.targetCue,
          model_name: this.state.selectedModel,
          max_dimension: this.state.maxDimension,
        }),
      });

      if (!res.ok) {
        const errText = await res.text();
        throw new Error(`HTTP ${res.status}: ${errText}`);
      }

      const evalResult = await res.json();
      this.state.evaluations[item.file_path] = evalResult;

      console.log('[PhotoRater] Analysis result:', evalResult);

      if (evalResult.success === false) {
        alert(`Analysis failed for '${item.file_name}':\n${evalResult.unbiased_summary || evalResult.error}\n\nTip: ${evalResult.actionable_improvements || ''}`);
      }

      this.renderDashboard();
      this.renderQueue();
      this.renderLeaderboard();

      if (this.state.currentModalPath === filePath || (this.state.currentModalPath && this.state.currentModalPath.toLowerCase() === filePath.toLowerCase())) {
        this.openModal(encodedFilePath);
      }
    } catch (err) {
      console.error(`[PhotoRater] Error analyzing photo '${item.file_name}':`, err);
      alert(`Error analyzing photo '${item.file_name}': ${err.message}`);
    } finally {
      if (overlay && overlay.parentNode) {
        overlay.parentNode.removeChild(overlay);
      }
    }
  }

  async analyzeCurrentModalPhoto() {
    if (this.state.currentModalPath) {
      const btn = document.getElementById('modal-analyze-btn');
      if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<span>⏳ Rating... this may take 30–90s</span>';
      }
      await this.analyzeSinglePhoto(encodeURIComponent(this.state.currentModalPath));
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = '<span>⚡ Rate / Re-Rate Photo</span>';
      }
    }
  }

  closeModal() {
    this.state.currentModalPath = null;
    document.getElementById('detail-modal').classList.remove('active');
  }

  async handleExportCSV() {
    const resultsList = Object.values(this.state.evaluations);
    if (resultsList.length === 0) {
      alert('No evaluation results available to export yet. Run batch analysis first.');
      return;
    }

    try {
      const res = await fetch('/api/export-csv', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ results: resultsList }),
      });

      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `photo_evaluations_leaderboard_${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } catch (err) {
      alert(`CSV Export failed: ${err.message}`);
    }
  }
}

// Instantiate on load
document.addEventListener('DOMContentLoaded', () => {
  window.appInstance = new PhotoRaterApp();
});
