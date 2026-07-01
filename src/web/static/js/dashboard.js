/* Clairvoyant-Optics Dashboard — v5.6.3
 * Apple HIG: keyboard navigation, ARIA, status announcements.
 */

(function () {
    'use strict';

    var STATUS_CLASS = {
        running: 'status-running',
        idle: 'status-idle',
        starting: 'status-idle',
        stopping: 'status-idle',
        error: 'status-error',
    };

    function statusBadgeHTML(state) {
        var s = state || 'disconnected';
        var cls = STATUS_CLASS[s] || 'status-disconnected';
        return '<span class="status-badge ' + cls + '">' + s.toUpperCase() + '</span>';
    }

    function renderStats(d) {
        var stats = [
            ['State', d.state || 'unknown'],
            ['Active Detections', d.active_detections || '0'],
            ['On Power', d.is_on_power ? 'Yes' : 'No'],
            ['Battery', d.battery_pct ? d.battery_pct + '%' : '—'],
            ['Home WiFi', d.is_home_wifi ? 'Yes' : 'No'],
            ['Suspended', d.suspended_reason || 'None'],
            ['Uptime', d.uptime_seconds ? Math.round(d.uptime_seconds) + 's' : '—'],
            ['Last Detection', d.last_detection || 'None'],
        ];
        var html = '';
        for (var i = 0; i < stats.length; i++) {
            html += '<div class="stat-row"><span class="stat-label">' + stats[i][0] +
                    '</span><span class="stat-value">' + stats[i][1] + '</span></div>';
        }
        return html;
    }

    function renderCameras(cameras) {
        if (!cameras || cameras.length === 0) {
            return '<div class="empty-state">No cameras configured</div>';
        }
        var html = '';
        for (var i = 0; i < cameras.length; i++) {
            var cam = cameras[i];
            var activeCls = cam.connected ? 'camera-active' : 'camera-inactive';
            var safeName = escapeHtml(cam.name || 'Unnamed');
            var safeUrl = escapeHtml(cam.stream_url || '—');
            html += '<div class="camera-item" data-testid="camera-item">' +
                    '<div class="camera-status ' + activeCls + '" aria-hidden="true"></div>' +
                    '<div class="camera-info">' +
                        '<div class="camera-name">' + safeName + '</div>' +
                        '<div class="camera-url">' + safeUrl + '</div>' +
                    '</div>' +
                    '<div class="camera-actions">' +
                        '<button type="button" class="btn btn--test" ' +
                                'data-testid="camera-test-btn" ' +
                                'data-camera-name="' + safeName + '" ' +
                                'aria-label="Test detection on ' + safeName + '">' +
                            '<span class="btn__icon" aria-hidden="true">▶</span>' +
                            '<span class="btn__label">Test</span>' +
                        '</button>' +
                    '</div>' +
                    '</div>';
        }
        return html;
    }

    function escapeHtml(s) {
        return String(s)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function loadStatus() {
        fetch('/api/status', { credentials: 'same-origin' })
            .then(function (r) { return r.json(); })
            .then(function (d) {
                var badge = document.getElementById('status-badge');
                if (badge) badge.innerHTML = statusBadgeHTML(d.state);
                var stats = document.getElementById('system-stats');
                if (stats) stats.innerHTML = renderStats(d) || '<div class="empty-state">No data</div>';
            })
            .catch(function () {
                var badge = document.getElementById('status-badge');
                if (badge) badge.innerHTML = statusBadgeHTML('disconnected');
                var stats = document.getElementById('system-stats');
                if (stats) stats.innerHTML = '<div class="empty-state">Daemon unreachable — start clairvoyantd first</div>';
            });
    }

    function loadCameras() {
        fetch('/api/cameras', { credentials: 'same-origin' })
            .then(function (r) { return r.json(); })
            .then(function (d) {
                var el = document.getElementById('cameras-list');
                if (el) el.innerHTML = renderCameras(d.cameras);
                wireCameraTestButtons();
            })
            .catch(function () {
                var el = document.getElementById('cameras-list');
                if (el) el.innerHTML = '<div class="empty-state">Failed to load cameras</div>';
            });
    }

    function wireCameraTestButtons() {
        var btns = document.querySelectorAll('[data-testid="camera-test-btn"]');
        for (var i = 0; i < btns.length; i++) {
            btns[i].addEventListener('click', function (e) {
                var name = e.currentTarget.getAttribute('data-camera-name');
                console.log('Test detection on', name);
                // FP-5 tulee toteuttamaan varsinaisen kutsun IPC:hen
                e.currentTarget.textContent = 'Testing…';
                setTimeout(function () { e.currentTarget.innerHTML =
                    '<span class="btn__icon" aria-hidden="true">✓</span><span class="btn__label">Done</span>'; }, 500);
            });
        }
    }

    function applyTheme(theme) {
        document.documentElement.setAttribute('data-theme', theme);
        var btn = document.querySelector('[data-testid="theme-toggle"]');
        if (btn) {
            btn.setAttribute('aria-pressed', theme === 'dark' ? 'true' : 'false');
        }
    }

    function initTheme() {
        var stored = null;
        try { stored = localStorage.getItem('clairvoyant-theme'); } catch (e) {}
        var prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
        var theme = stored || (prefersDark ? 'dark' : 'light');
        applyTheme(theme);
    }

    function wireThemeToggle() {
        var btn = document.querySelector('[data-testid="theme-toggle"]');
        if (!btn) return;
        btn.addEventListener('click', function () {
            var current = document.documentElement.getAttribute('data-theme') || 'light';
            var next = current === 'dark' ? 'light' : 'dark';
            applyTheme(next);
            try { localStorage.setItem('clairvoyant-theme', next); } catch (e) {}
        });
    }

    function wireRefresh() {
        var btn = document.querySelector('[data-testid="refresh-btn"]');
        if (!btn) return;
        btn.addEventListener('click', function () {
            loadStatus();
            loadCameras();
        });
    }

    function init() {
        initTheme();
        wireThemeToggle();
        wireRefresh();
        loadStatus();
        loadCameras();
        setInterval(loadStatus, 5000);
        setInterval(loadCameras, 30000);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
