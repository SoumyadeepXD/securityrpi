/* ====================================================================
   SENTRYPI Surveillance System - JavaScript Engine
   Logic Controller for Dashboard APIs, Web Sockets/Polling & UIs
   ==================================================================== */

document.addEventListener('DOMContentLoaded', () => {
    // --- Application Constants & Global State ---
    const API_URLS = {
        settings: '/api/settings',
        faces: '/api/faces',
        alerts: '/api/alerts',
        testTelegram: '/api/test_telegram',
        simulateIntruder: '/api/simulate_intruder'
    };

    let activeSystemState = true;
    let facesPollingTimer = null;
    let alertsPollingTimer = null;

    // --- UI Element Selectors ---
    const systemToggle = document.getElementById('system-toggle');
    const systemStatusText = document.getElementById('system-status-text');
    const statState = document.getElementById('stat-state');
    const statEnrolled = document.getElementById('stat-enrolled');
    const statThreats = document.getElementById('stat-threats');
    
    const cameraBadge = document.getElementById('camera-badge');
    const cameraPulse = document.getElementById('camera-pulse');
    const cameraErrorOverlay = document.getElementById('camera-error-overlay');
    const cameraErrorMsg = document.getElementById('camera-error-msg');
    const videoFeed = document.getElementById('video-feed');
    
    // Buttons
    const simulateIntruderBtn = document.getElementById('simulate-intruder-btn');
    const openSettingsBtn = document.getElementById('open-settings-btn');
    const closeSettingsBtn = document.getElementById('close-settings-btn');
    const settingsModal = document.getElementById('settings-modal');
    const clearAllAlertsBtn = document.getElementById('clear-all-alerts-btn');
    const testTelegramBtn = document.getElementById('btn-test-telegram');
    const settingsCancelBtn = document.getElementById('btn-settings-cancel');
    
    // Forms & Tabs
    const tabLinks = document.querySelectorAll('.tab-link');
    const tabContents = document.querySelectorAll('.tab-content');
    const enrollFaceForm = document.getElementById('enroll-face-form');
    const enrollNameInput = document.getElementById('enroll-name');
    const enrollImageFile = document.getElementById('enroll-image');
    const settingsForm = document.getElementById('settings-form');
    
    // Drag & Drop
    const dropZone = document.getElementById('drop-zone');
    const dropContents = document.getElementById('drop-contents');
    const uploadPreviewContainer = document.getElementById('upload-preview-container');
    const uploadPreview = document.getElementById('upload-preview');
    const btnClearUpload = document.getElementById('btn-clear-upload');
    
    // Containers
    const knownFacesGrid = document.getElementById('known-faces-grid');
    const alertsLogContainer = document.getElementById('alerts-log-container');
    const toastContainer = document.getElementById('toast-container');

    // Settings inputs
    const settingsToken = document.getElementById('settings-token');
    const settingsChatid = document.getElementById('settings-chatid');
    const settingsCooldown = document.getElementById('settings-cooldown');
    const settingsTolerance = document.getElementById('settings-tolerance');
    const settingsCamera = document.getElementById('settings-camera');
    const cooldownValLabel = document.getElementById('cooldown-val');
    const toleranceValLabel = document.getElementById('tolerance-val');

    // --- Interactive Toast Notification Engine ---
    function showToast(message, type = 'info', duration = 4000) {
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        
        let iconSvg = '';
        if (type === 'success') {
            iconSvg = `<svg class="toast-icon-green" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>`;
        } else if (type === 'danger') {
            iconSvg = `<svg class="toast-icon-red" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>`;
        } else {
            iconSvg = `<svg class="toast-icon-blue" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="16" x2="12" y2="12"></line><line x1="12" y1="8" x2="12.01" y2="8"></line></svg>`;
        }
        
        toast.innerHTML = `
            ${iconSvg}
            <span>${message}</span>
        `;
        
        toastContainer.appendChild(toast);
        
        // Automatic Fadeout
        setTimeout(() => {
            toast.style.animation = 'slide-toast 0.3s cubic-bezier(0.16, 1, 0.3, 1) reverse forwards';
            toast.style.opacity = '0';
            setTimeout(() => {
                if (toast.parentNode) {
                    toastContainer.removeChild(toast);
                }
            }, 300);
        }, duration);
    }

    // --- Tab Navigation Engine ---
    tabLinks.forEach(tab => {
        tab.addEventListener('click', () => {
            const targetTab = tab.getAttribute('data-tab');
            
            tabLinks.forEach(l => l.classList.remove('active'));
            tabContents.forEach(c => c.classList.remove('active'));
            
            tab.classList.add('active');
            document.getElementById(targetTab).classList.add('active');
        });
    });

    // --- Drag and Drop File Loader ---
    dropZone.addEventListener('click', () => enrollImageFile.click());

    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('dragover');
    });

    ['dragleave', 'dragend'].forEach(type => {
        dropZone.addEventListener(type, () => dropZone.classList.remove('dragover'));
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
        if (e.dataTransfer.files.length) {
            handleUploadedFile(e.dataTransfer.files[0]);
        }
    });

    enrollImageFile.addEventListener('change', (e) => {
        if (e.target.files.length) {
            handleUploadedFile(e.target.files[0]);
        }
    });

    function handleUploadedFile(file) {
        // Validate MIME type
        const validTypes = ['image/png', 'image/jpeg', 'image/jpg'];
        if (!validTypes.includes(file.type)) {
            showToast('Invalid file format. Upload only JPG, JPEG, or PNG images.', 'danger');
            enrollImageFile.value = '';
            return;
        }

        // Preview File
        const reader = new FileReader();
        reader.onload = (e) => {
            uploadPreview.src = e.target.result;
            dropContents.style.display = 'none';
            uploadPreviewContainer.style.display = 'flex';
        };
        reader.readAsDataURL(file);

        // Map files to hidden input if dropped
        const dataTransfer = new DataTransfer();
        dataTransfer.items.add(file);
        enrollImageFile.files = dataTransfer.files;
    }

    btnClearUpload.addEventListener('click', (e) => {
        e.stopPropagation();
        resetUploadField();
    });

    function resetUploadField() {
        enrollImageFile.value = '';
        uploadPreview.src = '#';
        dropContents.style.display = 'flex';
        uploadPreviewContainer.style.display = 'none';
    }

    // --- API Interactions ---

    // 1. Load configuration on start
    async function loadSystemConfig() {
        try {
            const response = await fetch(API_URLS.settings);
            if (!response.ok) throw new Error('API request failed');
            
            const data = await response.json();
            
            // Sync values to UI inputs
            settingsToken.value = data.telegram_token || '';
            settingsChatid.value = data.telegram_chat_id || '';
            settingsCooldown.value = data.cooldown_seconds || 60;
            settingsTolerance.value = data.face_tolerance || 0.55;
            settingsCamera.value = data.camera_index || 0;
            
            cooldownValLabel.textContent = `${data.cooldown_seconds}s`;
            toleranceValLabel.textContent = data.face_tolerance;

            // Sync hardware badge status
            if (data.is_mock_camera) {
                cameraBadge.textContent = 'SIMULATED MODE';
                cameraBadge.className = 'badge warning';
                cameraPulse.className = 'dot-blinking green-pulse';
            } else {
                cameraBadge.textContent = 'SURVEILLANCE CAM';
                cameraBadge.className = 'badge active';
                cameraPulse.className = 'dot-blinking green-pulse';
            }

            // Sync global active switch state
            activeSystemState = data.system_active;
            systemToggle.checked = activeSystemState;
            updateGlobalSystemTelemetry();

        } catch (error) {
            console.error('Failed to load settings:', error);
            showToast('Unable to fetch device server settings.', 'danger');
        }
    }

    // 2. Manage Global active state toggle switch
    systemToggle.addEventListener('change', async (e) => {
        const checked = e.target.checked;
        activeSystemState = checked;
        updateGlobalSystemTelemetry();

        try {
            const response = await fetch(API_URLS.settings);
            const currentConfig = await response.json();
            
            // We just override system_active and push it back
            currentConfig.system_active = checked;
            
            const postResponse = await fetch(API_URLS.settings, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(currentConfig)
            });

            if (!postResponse.ok) throw new Error('API save failed');
            
            const stateText = checked ? 'ACTIVATED' : 'PAUSED';
            showToast(`Security system successfully ${stateText}.`, checked ? 'success' : 'info');

        } catch (error) {
            console.error('Failed to toggle active state:', error);
            showToast('Error syncing system active state with server.', 'danger');
            // Revert UI toggle on error
            systemToggle.checked = !checked;
            activeSystemState = !checked;
            updateGlobalSystemTelemetry();
        }
    });

    function updateGlobalSystemTelemetry() {
        if (activeSystemState) {
            systemStatusText.textContent = 'SYSTEM ACTIVE';
            systemStatusText.style.color = 'var(--neon-green)';
            statState.textContent = 'ACTIVE';
            statState.className = 'telemetry-value active-color';
        } else {
            systemStatusText.textContent = 'SYSTEM SUSPENDED';
            systemStatusText.style.color = 'var(--text-muted)';
            statState.textContent = 'PAUSED';
            statState.className = 'telemetry-value';
        }
    }

    // 3. Save Settings from modal
    settingsForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        const payload = {
            telegram_token: settingsToken.value.trim(),
            telegram_chat_id: settingsChatid.value.trim(),
            cooldown_seconds: parseInt(settingsCooldown.value),
            face_tolerance: parseFloat(settingsTolerance.value),
            camera_index: parseInt(settingsCamera.value),
            system_active: systemToggle.checked
        };

        try {
            const response = await fetch(API_URLS.settings, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            if (!response.ok) throw new Error('Failed to update config.');

            showToast('Settings saved successfully.', 'success');
            closeSettingsPanel();
            
            // Reload configuration variables
            setTimeout(loadSystemConfig, 1000);

        } catch (error) {
            console.error('Error saving configs:', error);
            showToast('Failed to apply new settings.', 'danger');
        }
    });

    // 4. Test Telegram dispatch
    testTelegramBtn.addEventListener('click', async () => {
        testTelegramBtn.disabled = true;
        testTelegramBtn.textContent = 'Sending Test...';
        showToast('Initiating Telegram gateway connection test...', 'info');

        try {
            // First save form values temporarily so test runs with the latest input
            const payload = {
                telegram_token: settingsToken.value.trim(),
                telegram_chat_id: settingsChatid.value.trim(),
                cooldown_seconds: parseInt(settingsCooldown.value),
                face_tolerance: parseFloat(settingsTolerance.value),
                camera_index: parseInt(settingsCamera.value),
                system_active: systemToggle.checked
            };
            
            await fetch(API_URLS.settings, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            // Call test API
            const response = await fetch(API_URLS.testTelegram, { method: 'POST' });
            const data = await response.json();

            if (response.ok && data.success) {
                showToast('Telegram connection test initiated! Check your phone.', 'success');
            } else {
                showToast(data.error || 'Failed to dispatch test notification.', 'danger');
            }
        } catch (error) {
            console.error('Telegram test exception:', error);
            showToast('Connection error during Telegram API call.', 'danger');
        } finally {
            testTelegramBtn.disabled = false;
            testTelegramBtn.innerHTML = `
                <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"></line><polygon points="22 2 15 22 11 13 2 9 22 2"></polygon></svg>
                Test Connection (Send Snap)
            `;
            // Instantly poll logs to show the test log
            fetchAlertLogs();
        }
    });

    // 5. Query Enrolled Faces grid database
    async function fetchEnrolledFaces() {
        try {
            const response = await fetch(API_URLS.faces);
            if (!response.ok) throw new Error('API connection failed');
            
            const data = await response.json();
            statEnrolled.textContent = data.length;

            if (data.length === 0) {
                knownFacesGrid.innerHTML = `
                    <div class="empty-state">
                        <p>No face profiles enrolled. Switch to 'Register Face' tab to add your first profile.</p>
                    </div>
                `;
                return;
            }

            knownFacesGrid.innerHTML = '';
            data.forEach(face => {
                const card = document.createElement('div');
                card.className = 'face-profile-card';
                card.innerHTML = `
                    <button class="btn-delete-profile" title="Delete Profile" data-name="${face.name}">✖</button>
                    <div class="face-avatar-wrapper">
                        <img src="${face.thumbnail_url}" alt="${face.name}" onerror="this.outerHTML = '<svg class=\'default-avatar-svg\' viewBox=\'0 0 24 24\' fill=\'none\' stroke=\'currentColor\' stroke-width=\'1.5\'><path d=\'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2\'></path><circle cx=\'12\' cy=\'7\' r=\'4\'></circle></svg>';">
                    </div>
                    <div class="face-profile-name" title="${face.name.replace(/_/g, ' ')}">
                        ${face.name.replace(/_/g, ' ')}
                    </div>
                `;
                
                // Bind delete event
                card.querySelector('.btn-delete-profile').addEventListener('click', (e) => {
                    e.stopPropagation();
                    deleteFaceProfile(face.name);
                });
                
                knownFacesGrid.appendChild(card);
            });

        } catch (error) {
            console.error('Failed to fetch face profiles:', error);
        }
    }

    // 6. Enroll face profile
    enrollFaceForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        const submitBtn = document.getElementById('btn-enroll-submit');
        submitBtn.disabled = true;
        submitBtn.textContent = 'Analyzing and Enrolling...';

        const formData = new FormData();
        formData.append('name', enrollNameInput.value.trim());
        formData.append('image', enrollImageFile.files[0]);

        try {
            const response = await fetch(API_URLS.faces, {
                method: 'POST',
                body: formData
            });

            const data = await response.json();
            if (response.ok && data.success) {
                showToast(data.message, 'success');
                enrollNameInput.value = '';
                resetUploadField();
                
                // Switch back to grid view tab
                document.querySelector('[data-tab="faces-list-tab"]').click();
                fetchEnrolledFaces();
            } else {
                showToast(data.error || 'Face enrollment failed.', 'danger');
            }

        } catch (error) {
            console.error('Face upload error:', error);
            showToast('Network error during face submission.', 'danger');
        } finally {
            submitBtn.disabled = false;
            submitBtn.innerHTML = `
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="8.5" cy="7" r="4"></circle><line x1="20" y1="8" x2="20" y2="14"></line><line x1="23" y1="11" x2="17" y2="11"></line></svg>
                Save Profile
            `;
        }
    });

    // 7. Delete face profile
    async function deleteFaceProfile(name) {
        if (!confirm(`Are you sure you want to delete profile for: "${name.replace(/_/g, ' ')}"?`)) return;

        try {
            const response = await fetch(`${API_URLS.faces}/${name}`, {
                method: 'DELETE'
            });
            const data = await response.json();

            if (response.ok && data.success) {
                showToast(data.message, 'success');
                fetchEnrolledFaces();
            } else {
                showToast(data.error || 'Failed to delete profile.', 'danger');
            }
        } catch (error) {
            console.error('Delete face error:', error);
            showToast('Network error while deleting profile.', 'danger');
        }
    }

    // 8. Query Threat Incident Logs
    async function fetchAlertLogs() {
        try {
            const response = await fetch(API_URLS.alerts);
            if (!response.ok) throw new Error('API alerts connection error');
            
            const data = await response.json();
            statThreats.textContent = data.length;

            if (data.length === 0) {
                alertsLogContainer.innerHTML = `
                    <div class="empty-state">
                        <p>All clear. No threat intruder logs captured yet.</p>
                    </div>
                `;
                return;
            }

            alertsLogContainer.innerHTML = '';
            data.forEach(alert => {
                const item = document.createElement('div');
                item.className = 'timeline-item';
                
                // Set badge class
                let statusClass = 'status-sending';
                if (alert.status === 'Sent') statusClass = 'status-sent';
                else if (alert.status.startsWith('Failed') || alert.status.startsWith('Error')) statusClass = 'status-failed';
                
                item.innerHTML = `
                    <div class="timeline-marker"></div>
                    <div class="timeline-header">
                        <span class="timeline-title-text">🚨 THREAT INCIDENT</span>
                        <span class="timeline-time">${alert.timestamp}</span>
                    </div>
                    <div class="timeline-card-details">
                        <div class="threat-snap-thumbnail" title="Click to view image in full window">
                            <img src="${alert.image_url}" alt="Intruder Snapshot" onclick="window.open('${alert.image_url}', '_blank')">
                        </div>
                        <div class="timeline-info">
                            <div class="timeline-status">
                                <span class="timeline-status-badge ${statusClass}">${alert.status}</span>
                            </div>
                            <p class="timeline-desc" title="${alert.details}">${alert.details}</p>
                        </div>
                        <button class="btn-delete-log" title="Remove Record" data-id="${alert.id}">
                            <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path><line x1="10" y1="11" x2="10" y2="17"></line><line x1="14" y1="11" x2="14" y2="17"></line></svg>
                        </button>
                    </div>
                `;
                
                // Bind delete event
                item.querySelector('.btn-delete-log').addEventListener('click', () => {
                    deleteAlertLog(alert.id);
                });
                
                alertsLogContainer.appendChild(item);
            });

        } catch (error) {
            console.error('Failed to load alert logs:', error);
        }
    }

    // 9. Delete single alert log
    async function deleteAlertLog(id) {
        try {
            const response = await fetch(`${API_URLS.alerts}/${id}`, {
                method: 'DELETE'
            });
            const data = await response.json();

            if (response.ok && data.success) {
                showToast(data.message, 'success');
                fetchAlertLogs();
            } else {
                showToast(data.error || 'Failed to delete alert record.', 'danger');
            }
        } catch (error) {
            console.error('Delete alert error:', error);
            showToast('Network error while deleting alert log.', 'danger');
        }
    }

    // 10. Clear all alerts
    clearAllAlertsBtn.addEventListener('click', async () => {
        if (!confirm('Warning: This will permanently wipe all threat timeline logs and delete saved intruder snapshots. Proceed?')) return;

        try {
            const response = await fetch(API_URLS.alerts, {
                method: 'DELETE'
            });
            const data = await response.json();

            if (response.ok && data.success) {
                showToast(data.message, 'success');
                fetchAlertLogs();
            } else {
                showToast(data.error || 'Failed to purge alert database.', 'danger');
            }
        } catch (error) {
            console.error('Wipe alerts error:', error);
            showToast('Network error while clearing database logs.', 'danger');
        }
    });

    // 11. Trigger intruder simulation
    simulateIntruderBtn.addEventListener('click', async () => {
        if (!activeSystemState) {
            showToast('Surveillance state is suspended. Toggle switch to resume active monitoring first.', 'danger');
            return;
        }

        try {
            const response = await fetch(API_URLS.simulateIntruder, { method: 'POST' });
            const data = await response.json();
            
            if (response.ok && data.success) {
                showToast(data.message, 'success');
                // Poll logs rapidly to catch the simulated alert
                setTimeout(fetchAlertLogs, 2000);
            } else {
                showToast(data.error || 'Simulation trigger failed.', 'danger');
            }
        } catch (error) {
            console.error('Simulation exception:', error);
            showToast('Connection error during simulation call.', 'danger');
        }
    });

    // --- Configure sliders labels ---
    settingsCooldown.addEventListener('input', (e) => {
        cooldownValLabel.textContent = `${e.target.value}s`;
    });

    settingsTolerance.addEventListener('input', (e) => {
        toleranceValLabel.textContent = e.target.value;
    });

    // --- Modal Controls ---
    openSettingsBtn.addEventListener('click', () => {
        loadSystemConfig();
        settingsModal.style.display = 'flex';
    });

    function closeSettingsPanel() {
        settingsModal.style.display = 'none';
    }

    closeSettingsBtn.addEventListener('click', closeSettingsPanel);
    settingsCancelBtn.addEventListener('click', closeSettingsPanel);
    
    // Close modal if user clicks outside container card
    window.addEventListener('click', (e) => {
        if (e.target === settingsModal) {
            closeSettingsPanel();
        }
    });

    // --- Camera stream lifecycle monitoring ---
    videoFeed.addEventListener('error', () => {
        console.warn('Webcam stream disconnected. Visual feed is paused.');
        cameraErrorOverlay.style.display = 'flex';
        cameraErrorMsg.textContent = 'Feed offline. Check hardware connection.';
        cameraPulse.className = 'dot-blinking';
    });

    videoFeed.addEventListener('load', () => {
        cameraErrorOverlay.style.display = 'none';
    });

    // --- Polling Loops & Initializers ---
    
    // Initialize Dashboard variables
    loadSystemConfig();
    fetchEnrolledFaces();
    fetchAlertLogs();

    // Set polling timers (Real-time updates)
    // 1. Alerts logs poll: Fast refresh to sync intruder captures (3 seconds)
    alertsPollingTimer = setInterval(fetchAlertLogs, 3000);
    
    // 2. Enrolled profiles database sync: Normal refresh (10 seconds)
    facesPollingTimer = setInterval(fetchEnrolledFaces, 10000);
    
    // 3. System variables sync: Slow refresh (30 seconds)
    setInterval(loadSystemConfig, 30000);
});
