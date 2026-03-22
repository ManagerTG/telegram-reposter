// Telegram Reposting System - Frontend Application

class TelegramReposter {
    constructor() {
        // API endpoint configuration
        // Priority: 1. localStorage (user override), 2. Environment variable (if available), 3. default
        const envApiEndpoint = window.API_ENDPOINT || ''; // Set by backend template
        this.apiEndpoint = localStorage.getItem('apiEndpoint') || envApiEndpoint || '/api';
        this.apiKey = localStorage.getItem('apiKey') || '';
        this.currentSection = 'dashboard';
        this.refreshInterval = null;
        
        this.init();
    }

    init() {
        this.bindEvents();
        this.checkConnection();
        this.loadDashboard();
        this.startAutoRefresh();
    }

    bindEvents() {
        // Navigation
        document.querySelectorAll('.nav-item').forEach(item => {
            item.addEventListener('click', (e) => {
                const section = e.currentTarget.dataset.section;
                this.navigateTo(section);
            });
        });

        // Refresh button
        document.getElementById('refreshBtn').addEventListener('click', () => {
            this.refreshCurrentSection();
        });

        // Modal controls
        document.getElementById('modalClose').addEventListener('click', () => this.closeModal());
        document.getElementById('modalCancel').addEventListener('click', () => this.closeModal());
        document.getElementById('modalOverlay').addEventListener('click', (e) => {
            if (e.target === e.currentTarget) this.closeModal();
        });

        // Bot management
        document.getElementById('addBotBtn').addEventListener('click', () => this.showAddBotModal());

        // Source channels
        document.getElementById('addSourceBtn').addEventListener('click', () => this.showAddSourceModal());

        // Destination channels
        document.getElementById('addDestinationBtn').addEventListener('click', () => this.showAddDestinationModal());

        // Scheduler controls
        document.getElementById('startSchedulerBtn').addEventListener('click', () => this.startScheduler());
        document.getElementById('pauseSchedulerBtn').addEventListener('click', () => this.pauseScheduler());
        document.getElementById('stopSchedulerBtn').addEventListener('click', () => this.stopScheduler());

        // Queue controls
        document.getElementById('processQueueBtn').addEventListener('click', () => this.processQueue());
        document.getElementById('clearFailedBtn').addEventListener('click', () => this.clearFailedQueue());

        // Queue filters
        document.querySelectorAll('.filter-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
                e.currentTarget.classList.add('active');
                this.loadQueue(e.currentTarget.dataset.filter);
            });
        });

        // Log controls
        document.getElementById('clearLogsBtn').addEventListener('click', () => this.clearLogs());
        document.getElementById('exportLogsBtn').addEventListener('click', () => this.exportLogs());
        document.getElementById('logLevelFilter').addEventListener('change', () => this.loadLogs());
        document.getElementById('logCategoryFilter').addEventListener('change', () => this.loadLogs());

        // Settings
        document.getElementById('saveSettingsBtn').addEventListener('click', () => this.saveSettings());
    }

    // API Methods
    async apiCall(endpoint, method = 'GET', data = null) {
        const headers = {
            'Content-Type': 'application/json'
        };

        if (this.apiKey) {
            headers['X-API-Key'] = this.apiKey;
        }

        const options = {
            method,
            headers
        };

        if (data) {
            options.body = JSON.stringify(data);
        }

        try {
            const response = await fetch(`${this.apiEndpoint}${endpoint}`, options);
            const result = await response.json();

            if (!response.ok) {
                throw new Error(result.error || 'API request failed');
            }

            return result;
        } catch (error) {
            console.error('API Error:', error);
            throw error;
        }
    }

    // Connection Check
    async checkConnection() {
        try {
            await this.apiCall('/health');
            this.updateConnectionStatus(true);
        } catch (error) {
            this.updateConnectionStatus(false);
        }
    }

    updateConnectionStatus(connected) {
        const dot = document.getElementById('connectionStatus');
        const text = document.getElementById('connectionText');

        if (connected) {
            dot.classList.add('connected');
            dot.classList.remove('disconnected');
            text.textContent = 'Connected';
        } else {
            dot.classList.add('disconnected');
            dot.classList.remove('connected');
            text.textContent = 'Disconnected';
        }
    }

    // Navigation
    navigateTo(section) {
        // Update nav items
        document.querySelectorAll('.nav-item').forEach(item => {
            item.classList.remove('active');
            if (item.dataset.section === section) {
                item.classList.add('active');
            }
        });

        // Update sections
        document.querySelectorAll('.content-section').forEach(sec => {
            sec.classList.remove('active');
        });

        const targetSection = document.getElementById(`${section}-section`);
        if (targetSection) {
            targetSection.classList.add('active');
        }

        // Update page title
        const titles = {
            dashboard: 'Dashboard',
            bots: 'Bot Management',
            sources: 'Source Channels',
            destinations: 'Destination Channels',
            scheduler: 'Scheduler',
            queue: 'Queue',
            logs: 'Logs & Errors',
            settings: 'Settings'
        };

        document.getElementById('pageTitle').textContent = titles[section] || 'Dashboard';
        this.currentSection = section;

        // Load section data
        this.loadSectionData(section);
    }

    loadSectionData(section) {
        switch (section) {
            case 'dashboard':
                this.loadDashboard();
                break;
            case 'bots':
                this.loadBots();
                break;
            case 'sources':
                this.loadSources();
                break;
            case 'destinations':
                this.loadDestinations();
                break;
            case 'scheduler':
                this.loadScheduler();
                break;
            case 'queue':
                this.loadQueue();
                break;
            case 'logs':
                this.loadLogs();
                break;
            case 'settings':
                this.loadSettings();
                break;
        }
    }

    refreshCurrentSection() {
        this.loadSectionData(this.currentSection);
        this.showToast('Refreshed successfully', 'success');
    }

    // Dashboard
    async loadDashboard() {
        try {
            const stats = await this.apiCall('/stats');
            this.updateDashboardStats(stats);
            this.loadRecentActivity();
        } catch (error) {
            console.error('Failed to load dashboard:', error);
        }
    }

    updateDashboardStats(stats) {
        document.getElementById('totalBots').textContent = stats.total_bots || 0;
        document.getElementById('totalSources').textContent = stats.total_sources || 0;
        document.getElementById('totalDestinations').textContent = stats.total_destinations || 0;
        document.getElementById('queueSize').textContent = stats.queue_size || 0;
        document.getElementById('postedToday').textContent = stats.posted_today || 0;
        document.getElementById('errorsToday').textContent = stats.errors_today || 0;
    }

    async loadRecentActivity() {
        try {
            const activity = await this.apiCall('/activity');
            this.renderActivityList(activity);
        } catch (error) {
            console.error('Failed to load activity:', error);
        }
    }

    renderActivityList(activities) {
        const container = document.getElementById('recentActivity');
        
        if (!activities || activities.length === 0) {
            container.innerHTML = '<p class="empty-state">No recent activity</p>';
            return;
        }

        container.innerHTML = activities.map(activity => `
            <div class="activity-item">
                <div class="activity-icon">${this.getActivityIcon(activity.type)}</div>
                <div class="activity-content">
                    <div class="activity-title">${activity.message}</div>
                    <div class="activity-time">${this.formatTime(activity.timestamp)}</div>
                </div>
            </div>
        `).join('');
    }

    getActivityIcon(type) {
        const icons = {
            bot_added: '🤖',
            bot_removed: '🤖',
            message_posted: '✅',
            message_failed: '❌',
            channel_added: '📥',
            channel_removed: '📥',
            scheduler_started: '▶️',
            scheduler_stopped: '⏹️'
        };
        return icons[type] || '📋';
    }

    // Bot Management
    async loadBots() {
        try {
            const result = await this.apiCall('/bots');
            this.renderBotList(result.bots || []);
        } catch (error) {
            console.error('Failed to load bots:', error);
            document.getElementById('botList').innerHTML = '<p class="empty-state">Failed to load bots</p>';
        }
    }

    renderBotList(bots) {
        const container = document.getElementById('botList');

        if (bots.length === 0) {
            container.innerHTML = '<p class="empty-state">No bots configured. Add your first bot to get started.</p>';
            return;
        }

        container.innerHTML = bots.map(bot => `
            <div class="bot-card">
                <div class="card-header">
                    <div>
                        <div class="card-title">@${bot.username || 'Unknown'}</div>
                        <div class="card-subtitle">${bot.first_name || 'Bot'} • ${bot.is_active ? 'Active' : 'Inactive'}</div>
                    </div>
                    <div class="card-actions">
                        <button class="btn btn-secondary" onclick="app.editBot(${bot.id})">Edit</button>
                        <button class="btn btn-danger" onclick="app.deleteBot(${bot.id})">Delete</button>
                    </div>
                </div>
                <div class="card-stats">
                    <div class="card-stat">
                        <div class="card-stat-value">${bot.source_count || 0}</div>
                        <div class="card-stat-label">Sources</div>
                    </div>
                    <div class="card-stat">
                        <div class="card-stat-value">${bot.destination_count || 0}</div>
                        <div class="card-stat-label">Destinations</div>
                    </div>
                    <div class="card-stat">
                        <div class="card-stat-value">${bot.messages_posted || 0}</div>
                        <div class="card-stat-label">Posted</div>
                    </div>
                </div>
            </div>
        `).join('');
    }

    showAddBotModal() {
        this.showModal('Add New Bot', `
            <div class="form-group">
                <label for="botToken">Bot Token</label>
                <input type="text" id="botToken" class="form-input" placeholder="Enter bot token from @BotFather">
            </div>
            <div class="form-group">
                <label for="botName">Bot Name (Optional)</label>
                <input type="text" id="botName" class="form-input" placeholder="Custom name for this bot">
            </div>
        `, async () => {
            const token = document.getElementById('botToken').value.trim();
            const name = document.getElementById('botName').value.trim();

            if (!token) {
                this.showToast('Please enter a bot token', 'error');
                return;
            }

            try {
                await this.apiCall('/bots', 'POST', { token, name });
                this.closeModal();
                this.loadBots();
                this.showToast('Bot added successfully', 'success');
            } catch (error) {
                this.showToast(error.message, 'error');
            }
        });
    }

    async editBot(botId) {
        try {
            const result = await this.apiCall(`/bots/${botId}`);
            const bot = result.bot;

            this.showModal('Edit Bot', `
                <div class="form-group">
                    <label for="editBotName">Bot Name</label>
                    <input type="text" id="editBotName" class="form-input" value="${bot.name || ''}">
                </div>
                <div class="form-group">
                    <label>
                        <input type="checkbox" id="editBotActive" class="form-checkbox" ${bot.is_active ? 'checked' : ''}>
                        Active
                    </label>
                </div>
            `, async () => {
                const name = document.getElementById('editBotName').value.trim();
                const isActive = document.getElementById('editBotActive').checked;

                try {
                    await this.apiCall(`/bots/${botId}`, 'PUT', { name, is_active: isActive });
                    this.closeModal();
                    this.loadBots();
                    this.showToast('Bot updated successfully', 'success');
                } catch (error) {
                    this.showToast(error.message, 'error');
                }
            });
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    async deleteBot(botId) {
        if (!confirm('Are you sure you want to delete this bot?')) return;

        try {
            await this.apiCall(`/bots/${botId}`, 'DELETE');
            this.loadBots();
            this.showToast('Bot deleted successfully', 'success');
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    // Source Channels
    async loadSources() {
        try {
            const result = await this.apiCall('/sources');
            this.renderSourceList(result.sources || []);
        } catch (error) {
            console.error('Failed to load sources:', error);
            document.getElementById('sourceList').innerHTML = '<p class="empty-state">Failed to load source channels</p>';
        }
    }

    renderSourceList(sources) {
        const container = document.getElementById('sourceList');

        if (sources.length === 0) {
            container.innerHTML = '<p class="empty-state">No source channels configured.</p>';
            return;
        }

        container.innerHTML = sources.map(source => `
            <div class="channel-card">
                <div class="card-header">
                    <div>
                        <div class="card-title">${source.title || source.channel_id}</div>
                        <div class="card-subtitle">
                            ${source.channel_id} • 
                            <span class="badge ${source.verification_status === 'valid' ? 'badge-success' : 'badge-warning'}">
                                ${source.verification_status}
                            </span>
                        </div>
                    </div>
                    <div class="card-actions">
                        <button class="btn btn-secondary" onclick="app.scrapeSource(${source.id})">Scrape</button>
                        <button class="btn btn-danger" onclick="app.deleteSource(${source.id})">Delete</button>
                    </div>
                </div>
                <div class="card-stats">
                    <div class="card-stat">
                        <div class="card-stat-value">${source.total_messages || 0}</div>
                        <div class="card-stat-label">Messages</div>
                    </div>
                    <div class="card-stat">
                        <div class="card-stat-value">${source.last_scraped ? this.formatDate(source.last_scraped) : 'Never'}</div>
                        <div class="card-stat-label">Last Scraped</div>
                    </div>
                </div>
            </div>
        `).join('');
    }

    showAddSourceModal() {
        this.showModal('Add Source Channel', `
            <div class="form-group">
                <label for="sourceChannelId">Channel ID or Username</label>
                <input type="text" id="sourceChannelId" class="form-input" placeholder="@channelname or -1001234567890">
            </div>
            <div class="form-group">
                <label for="sourceBotId">Bot</label>
                <select id="sourceBotId" class="form-input">
                    <option value="">Select a bot</option>
                </select>
            </div>
        `, async () => {
            const channelId = document.getElementById('sourceChannelId').value.trim();
            const botId = document.getElementById('sourceBotId').value;

            if (!channelId || !botId) {
                this.showToast('Please fill in all fields', 'error');
                return;
            }

            try {
                await this.apiCall('/sources', 'POST', { channel_id: channelId, bot_id: parseInt(botId) });
                this.closeModal();
                this.loadSources();
                this.showToast('Source channel added successfully', 'success');
            } catch (error) {
                this.showToast(error.message, 'error');
            }
        });

        // Load bots for selection
        this.loadBotsForSelect('sourceBotId');
    }

    async scrapeSource(sourceId) {
        try {
            this.showToast('Starting scrape...', 'info');
            await this.apiCall(`/sources/${sourceId}/scrape`, 'POST');
            this.loadSources();
            this.showToast('Scraping completed', 'success');
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    async deleteSource(sourceId) {
        if (!confirm('Are you sure you want to delete this source channel?')) return;

        try {
            await this.apiCall(`/sources/${sourceId}`, 'DELETE');
            this.loadSources();
            this.showToast('Source channel deleted successfully', 'success');
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    // Destination Channels
    async loadDestinations() {
        try {
            const result = await this.apiCall('/destinations');
            this.renderDestinationList(result.destinations || []);
        } catch (error) {
            console.error('Failed to load destinations:', error);
            document.getElementById('destinationList').innerHTML = '<p class="empty-state">Failed to load destination channels</p>';
        }
    }

    renderDestinationList(destinations) {
        const container = document.getElementById('destinationList');

        if (destinations.length === 0) {
            container.innerHTML = '<p class="empty-state">No destination channels configured.</p>';
            return;
        }

        container.innerHTML = destinations.map(dest => `
            <div class="channel-card">
                <div class="card-header">
                    <div>
                        <div class="card-title">${dest.title || dest.channel_id}</div>
                        <div class="card-subtitle">
                            ${dest.channel_id} • 
                            <span class="badge ${dest.verification_status === 'valid' ? 'badge-success' : 'badge-warning'}">
                                ${dest.verification_status}
                            </span>
                        </div>
                    </div>
                    <div class="card-actions">
                        <button class="btn btn-secondary" onclick="app.editDestination(${dest.id})">Edit</button>
                        <button class="btn btn-danger" onclick="app.deleteDestination(${dest.id})">Delete</button>
                    </div>
                </div>
                <div class="card-stats">
                    <div class="card-stat">
                        <div class="card-stat-value">${dest.messages_posted || 0}</div>
                        <div class="card-stat-label">Posted</div>
                    </div>
                    <div class="card-stat">
                        <div class="card-stat-value">${dest.is_active ? 'Active' : 'Inactive'}</div>
                        <div class="card-stat-label">Status</div>
                    </div>
                </div>
            </div>
        `).join('');
    }

    showAddDestinationModal() {
        this.showModal('Add Destination Channel', `
            <div class="form-group">
                <label for="destChannelId">Channel ID or Username</label>
                <input type="text" id="destChannelId" class="form-input" placeholder="@channelname or -1001234567890">
            </div>
            <div class="form-group">
                <label for="destBotId">Bot</label>
                <select id="destBotId" class="form-input">
                    <option value="">Select a bot</option>
                </select>
            </div>
        `, async () => {
            const channelId = document.getElementById('destChannelId').value.trim();
            const botId = document.getElementById('destBotId').value;

            if (!channelId || !botId) {
                this.showToast('Please fill in all fields', 'error');
                return;
            }

            try {
                await this.apiCall('/destinations', 'POST', { channel_id: channelId, bot_id: parseInt(botId) });
                this.closeModal();
                this.loadDestinations();
                this.showToast('Destination channel added successfully', 'success');
            } catch (error) {
                this.showToast(error.message, 'error');
            }
        });

        this.loadBotsForSelect('destBotId');
    }

    async editDestination(destId) {
        try {
            const result = await this.apiCall(`/destinations/${destId}`);
            const dest = result.destination;

            this.showModal('Edit Destination Channel', `
                <div class="form-group">
                    <label>
                        <input type="checkbox" id="editDestActive" class="form-checkbox" ${dest.is_active ? 'checked' : ''}>
                        Active
                    </label>
                </div>
            `, async () => {
                const isActive = document.getElementById('editDestActive').checked;

                try {
                    await this.apiCall(`/destinations/${destId}`, 'PUT', { is_active: isActive });
                    this.closeModal();
                    this.loadDestinations();
                    this.showToast('Destination updated successfully', 'success');
                } catch (error) {
                    this.showToast(error.message, 'error');
                }
            });
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    async deleteDestination(destId) {
        if (!confirm('Are you sure you want to delete this destination channel?')) return;

        try {
            await this.apiCall(`/destinations/${destId}`, 'DELETE');
            this.loadDestinations();
            this.showToast('Destination deleted successfully', 'success');
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    // Scheduler
    async loadScheduler() {
        try {
            const result = await this.apiCall('/scheduler/status');
            this.updateSchedulerStatus(result);
        } catch (error) {
            console.error('Failed to load scheduler:', error);
        }
    }

    updateSchedulerStatus(status) {
        document.getElementById('postsPerHour').textContent = status.posts_per_hour || 20;
        document.getElementById('nextPostIn').textContent = status.next_post_in || '--:--';
        document.getElementById('postsToday').textContent = status.posts_today || 0;
        document.getElementById('rateLimitStatus').textContent = status.rate_limit_status || 'Normal';
    }

    async startScheduler() {
        try {
            await this.apiCall('/scheduler/start', 'POST');
            this.loadScheduler();
            this.showToast('Scheduler started', 'success');
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    async pauseScheduler() {
        try {
            await this.apiCall('/scheduler/pause', 'POST');
            this.loadScheduler();
            this.showToast('Scheduler paused', 'success');
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    async stopScheduler() {
        try {
            await this.apiCall('/scheduler/stop', 'POST');
            this.loadScheduler();
            this.showToast('Scheduler stopped', 'success');
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    // Queue
    async loadQueue(filter = 'all') {
        try {
            const result = await this.apiCall(`/queue?filter=${filter}`);
            this.renderQueueList(result.items || []);
        } catch (error) {
            console.error('Failed to load queue:', error);
            document.getElementById('queueList').innerHTML = '<p class="empty-state">Failed to load queue</p>';
        }
    }

    renderQueueList(items) {
        const container = document.getElementById('queueList');

        if (items.length === 0) {
            container.innerHTML = '<p class="empty-state">Queue is empty</p>';
            return;
        }

        container.innerHTML = items.map(item => `
            <div class="queue-item">
                <div class="queue-info">
                    <div class="card-title">${item.content_preview || 'No content'}</div>
                    <div class="card-subtitle">
                        ${item.source_channel} → ${item.destination_channel} • 
                        ${this.formatTime(item.created_at)}
                    </div>
                </div>
                <span class="queue-status ${item.status}">${item.status}</span>
            </div>
        `).join('');
    }

    async processQueue() {
        try {
            this.showToast('Processing queue...', 'info');
            await this.apiCall('/queue/process', 'POST');
            this.loadQueue();
            this.showToast('Queue processed', 'success');
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    async clearFailedQueue() {
        if (!confirm('Are you sure you want to clear all failed items?')) return;

        try {
            await this.apiCall('/queue/clear-failed', 'DELETE');
            this.loadQueue();
            this.showToast('Failed items cleared', 'success');
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    // Logs
    async loadLogs() {
        const level = document.getElementById('logLevelFilter').value;
        const category = document.getElementById('logCategoryFilter').value;

        try {
            const result = await this.apiCall(`/logs?level=${level}&category=${category}`);
            this.renderLogList(result.logs || []);
        } catch (error) {
            console.error('Failed to load logs:', error);
            document.getElementById('logList').innerHTML = '<p class="empty-state">Failed to load logs</p>';
        }
    }

    renderLogList(logs) {
        const container = document.getElementById('logList');

        if (logs.length === 0) {
            container.innerHTML = '<p class="empty-state">No logs available</p>';
            return;
        }

        container.innerHTML = logs.map(log => `
            <div class="log-item ${log.level.toLowerCase()}">
                <div class="log-time">${this.formatTime(log.timestamp)}</div>
                <div class="log-content">
                    <div>
                        <span class="log-level ${log.level.toLowerCase()}">${log.level.toUpperCase()}</span>
                        <span class="log-message">${log.message}</span>
                    </div>
                    <div class="log-category">${log.category}</div>
                </div>
            </div>
        `).join('');
    }

    async clearLogs() {
        if (!confirm('Are you sure you want to clear all logs?')) return;

        try {
            await this.apiCall('/logs', 'DELETE');
            this.loadLogs();
            this.showToast('Logs cleared', 'success');
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    async exportLogs() {
        try {
            const result = await this.apiCall('/logs/export');
            const blob = new Blob([JSON.stringify(result.logs, null, 2)], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `logs_${new Date().toISOString()}.json`;
            a.click();
            URL.revokeObjectURL(url);
            this.showToast('Logs exported', 'success');
        } catch (error) {
            this.showToast(error.message, 'error');
        }
    }

    // Settings
    loadSettings() {
        document.getElementById('apiEndpoint').value = this.apiEndpoint;
        document.getElementById('apiKey').value = this.apiKey;
    }

    saveSettings() {
        this.apiEndpoint = document.getElementById('apiEndpoint').value.trim();
        this.apiKey = document.getElementById('apiKey').value.trim();

        localStorage.setItem('apiEndpoint', this.apiEndpoint);
        localStorage.setItem('apiKey', this.apiKey);

        this.showToast('Settings saved', 'success');
        this.checkConnection();
    }

    // Helper Methods
    async loadBotsForSelect(selectId) {
        try {
            const result = await this.apiCall('/bots');
            const select = document.getElementById(selectId);
            select.innerHTML = '<option value="">Select a bot</option>' +
                result.bots.map(bot => `<option value="${bot.id}">@${bot.username || bot.first_name}</option>`).join('');
        } catch (error) {
            console.error('Failed to load bots:', error);
        }
    }

    formatTime(timestamp) {
        if (!timestamp) return 'N/A';
        const date = new Date(timestamp);
        return date.toLocaleString();
    }

    formatDate(timestamp) {
        if (!timestamp) return 'Never';
        const date = new Date(timestamp);
        return date.toLocaleDateString();
    }

    // Modal
    showModal(title, body, onConfirm) {
        document.getElementById('modalTitle').textContent = title;
        document.getElementById('modalBody').innerHTML = body;
        document.getElementById('modalOverlay').classList.add('active');

        const confirmBtn = document.getElementById('modalConfirm');
        confirmBtn.onclick = onConfirm;
    }

    closeModal() {
        document.getElementById('modalOverlay').classList.remove('active');
    }

    // Toast
    showToast(message, type = 'info') {
        const container = document.getElementById('toastContainer');
        const toast = document.createElement('div');
        toast.className = `toast ${type}`;

        const icons = {
            success: '✅',
            error: '❌',
            warning: '⚠️',
            info: 'ℹ️'
        };

        toast.innerHTML = `
            <span class="toast-icon">${icons[type]}</span>
            <span class="toast-message">${message}</span>
            <button class="toast-close">&times;</button>
        `;

        container.appendChild(toast);

        toast.querySelector('.toast-close').addEventListener('click', () => {
            toast.remove();
        });

        setTimeout(() => {
            toast.remove();
        }, 5000);
    }

    // Auto Refresh
    startAutoRefresh() {
        this.refreshInterval = setInterval(() => {
            this.checkConnection();
            if (this.currentSection === 'dashboard') {
                this.loadDashboard();
            }
        }, 30000); // Refresh every 30 seconds
    }

    stopAutoRefresh() {
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
            this.refreshInterval = null;
        }
    }
}

// Initialize the application
const app = new TelegramReposter();
