import re

with open('index.html', 'r', encoding='utf-8') as f:
    text = f.read()

# ---------------------------------------------------------
# 1. FIX BROKEN @media (max-width: 960px) & UPGRADE PRO CSS
# ---------------------------------------------------------
media_marker = """        /* Responsive */
        @media (max-width: 960px) {
            .dashboard-layout {
                flex-direction: column;
            }
            .sidebar {
                width: 100%;
                min-width: 100%;
                position: static;
                max-height: none;
            }"""

style_end_marker = "</style>"
idx_media = text.find(media_marker)
idx_style_end = text.find(style_end_marker, idx_media)
assert idx_media != -1 and idx_style_end != -1, "Could not locate CSS media/style markers"

pro_css_block = """        /* Responsive */
        @media (max-width: 960px) {
            .dashboard-layout {
                flex-direction: column;
            }
            .sidebar {
                width: 100%;
                min-width: 100%;
                position: static;
                max-height: none;
            }
            .log-stats-strip {
                grid-template-columns: repeat(2, 1fr) !important;
            }
        }

        /* Pro Match Action Buttons (Delete & Restore) */
        .match-row-actions {
            display: flex;
            align-items: center;
            gap: 6px;
            margin-top: 6px;
        }
        .btn-action-delete {
            background: rgba(239, 68, 68, 0.12);
            color: #fca5a5;
            border: 1px solid rgba(239, 68, 68, 0.38);
            padding: 3px 10px;
            border-radius: 5px;
            font-size: 0.72em;
            font-weight: 700;
            letter-spacing: 0.02em;
            cursor: pointer;
            display: inline-flex;
            align-items: center;
            gap: 5px;
            transition: all 0.16s cubic-bezier(0.16, 1, 0.3, 1);
            white-space: nowrap;
            font-family: inherit;
        }
        .btn-action-delete:hover {
            background: #dc2626;
            color: #ffffff;
            border-color: #ef4444;
            box-shadow: 0 0 12px rgba(239, 68, 68, 0.45);
            transform: translateY(-1px);
        }
        .btn-action-delete:active {
            transform: translateY(0);
        }
        .btn-action-restore {
            background: rgba(16, 185, 129, 0.14);
            color: #6ee7b7;
            border: 1px solid rgba(16, 185, 129, 0.45);
            padding: 3px 10px;
            border-radius: 5px;
            font-size: 0.72em;
            font-weight: 700;
            letter-spacing: 0.02em;
            cursor: pointer;
            display: inline-flex;
            align-items: center;
            gap: 5px;
            transition: all 0.16s cubic-bezier(0.16, 1, 0.3, 1);
            white-space: nowrap;
            font-family: inherit;
        }
        .btn-action-restore:hover {
            background: #059669;
            color: #ffffff;
            border-color: #10b981;
            box-shadow: 0 0 12px rgba(16, 185, 129, 0.45);
            transform: translateY(-1px);
        }
        .row-fade-out {
            opacity: 0 !important;
            transform: translateX(12px) scale(0.985);
            transition: all 0.2s ease-out;
            pointer-events: none;
        }
        .row-is-deleted {
            background-color: rgba(239, 68, 68, 0.07) !important;
            border-left: 3px solid #ef4444 !important;
        }
        .deleted-mode-banner {
            background: linear-gradient(90deg, rgba(220, 38, 38, 0.16), rgba(15, 23, 42, 0.96));
            border: 1px solid rgba(239, 68, 68, 0.45);
            border-radius: 8px;
            padding: 11px 16px;
            margin-bottom: 14px;
            color: #fecaca;
            font-size: 0.84em;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            box-shadow: 0 4px 16px rgba(0, 0, 0, 0.35);
        }
        .deleted-banner-left {
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .deleted-banner-tag {
            background: #ef4444;
            color: #ffffff;
            font-family: monospace;
            font-size: 0.78em;
            font-weight: 800;
            padding: 2px 7px;
            border-radius: 4px;
            letter-spacing: 0.05em;
            flex-shrink: 0;
        }
        .btn-banner-exit-vault {
            background: rgba(255, 255, 255, 0.08);
            color: #e2e8f0;
            border: 1px solid rgba(255, 255, 255, 0.18);
            padding: 5px 11px;
            border-radius: 5px;
            font-size: 0.82em;
            font-weight: 700;
            cursor: pointer;
            white-space: nowrap;
            transition: all 0.15s ease;
        }
        .btn-banner-exit-vault:hover {
            background: rgba(255, 255, 255, 0.16);
            color: #ffffff;
        }

        /* Sidebar Deleted Matches Vault */
        .sidebar-section-divider {
            margin: 16px 0 12px 0;
            border-top: 1px solid #1e293b;
            padding-top: 4px;
        }
        .sidebar-deleted-box {
            background: linear-gradient(180deg, rgba(15, 23, 42, 0.92), rgba(11, 17, 32, 0.96));
            border: 1px solid rgba(239, 68, 68, 0.32);
            border-radius: 8px;
            padding: 12px;
            display: flex;
            flex-direction: column;
            gap: 9px;
            transition: border-color 0.25s ease, box-shadow 0.25s ease;
        }
        .sidebar-deleted-box.vault-pulse {
            border-color: #ef4444;
            box-shadow: 0 0 18px rgba(239, 68, 68, 0.35);
        }
        .sidebar-deleted-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 6px;
        }
        .sidebar-deleted-title-wrap {
            display: flex;
            align-items: center;
            gap: 7px;
            color: #fca5a5;
        }
        .sidebar-deleted-heading {
            font-size: 0.78em;
            font-weight: 800;
            letter-spacing: 0.06em;
            color: #fca5a5;
        }
        .sidebar-deleted-actions-right {
            display: flex;
            align-items: center;
            gap: 6px;
        }
        .sidebar-restore-all-btn {
            background: rgba(16, 185, 129, 0.14);
            color: #6ee7b7;
            border: 1px solid rgba(16, 185, 129, 0.35);
            border-radius: 4px;
            padding: 2px 7px;
            font-size: 0.68em;
            font-weight: 700;
            cursor: pointer;
            transition: all 0.15s ease;
        }
        .sidebar-restore-all-btn:hover {
            background: #059669;
            color: #ffffff;
        }
        .sidebar-deleted-badge {
            background: rgba(239, 68, 68, 0.2);
            color: #fca5a5;
            border: 1px solid rgba(239, 68, 68, 0.4);
            padding: 1px 7px;
            border-radius: 9999px;
            font-size: 0.72em;
            font-weight: 800;
            font-family: monospace;
            transition: all 0.2s ease;
        }
        .sidebar-deleted-badge.badge-has-deleted {
            background: #ef4444;
            color: #ffffff;
            border-color: #ef4444;
            box-shadow: 0 0 10px rgba(239, 68, 68, 0.55);
        }
        .sidebar-deleted-toggle-row {
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 8px 10px;
            background: rgba(30, 41, 59, 0.75);
            border: 1px solid #334155;
            border-radius: 6px;
            cursor: pointer;
            transition: all 0.15s ease;
            user-select: none;
        }
        .sidebar-deleted-toggle-row:hover {
            border-color: #f87171;
            background: rgba(239, 68, 68, 0.12);
        }
        .deleted-checkbox {
            accent-color: #ef4444;
            width: 15px;
            height: 15px;
            cursor: pointer;
            margin: 0;
        }
        .deleted-toggle-label {
            font-size: 0.78em;
            font-weight: 700;
            color: #e2e8f0;
        }
        .sidebar-deleted-hint {
            font-size: 0.7em;
            color: #94a3b8;
            line-height: 1.35;
        }
        .sidebar-deleted-list {
            display: flex;
            flex-direction: column;
            gap: 6px;
            max-height: 210px;
            overflow-y: auto;
            padding-right: 2px;
        }
        .sidebar-deleted-empty {
            font-size: 0.72em;
            color: #64748b;
            font-style: italic;
            text-align: center;
            padding: 8px 0;
            border: 1px dashed #1e293b;
            border-radius: 5px;
        }
        .sidebar-deleted-item {
            background: #0b1120;
            border: 1px solid #1e293b;
            border-left: 2px solid #ef4444;
            border-radius: 5px;
            padding: 6px 8px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 6px;
        }
        .sidebar-deleted-info {
            display: flex;
            flex-direction: column;
            min-width: 0;
            flex: 1;
        }
        .sidebar-deleted-name {
            font-size: 0.74em;
            font-weight: 700;
            color: #e2e8f0;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .sidebar-deleted-meta {
            font-size: 0.67em;
            color: #64748b;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .sidebar-quick-restore-btn {
            background: rgba(16, 185, 129, 0.16);
            color: #6ee7b7;
            border: 1px solid rgba(16, 185, 129, 0.42);
            border-radius: 4px;
            padding: 3px 8px;
            font-size: 0.69em;
            font-weight: 700;
            cursor: pointer;
            flex-shrink: 0;
            display: inline-flex;
            align-items: center;
            gap: 3px;
            transition: all 0.15s ease;
        }
        .sidebar-quick-restore-btn:hover {
            background: #059669;
            color: #ffffff;
            box-shadow: 0 0 8px rgba(16, 185, 129, 0.45);
        }

        /* Header Audit Log Button */
        .btn-log-audit {
            background: linear-gradient(135deg, #0f172a, #172554);
            color: #e0f2fe;
            border: 1px solid rgba(56, 189, 248, 0.45);
            padding: 9px 15px;
            font-weight: 700;
            font-size: 0.85em;
            border-radius: 6px;
            cursor: pointer;
            display: inline-flex;
            align-items: center;
            gap: 8px;
            transition: all 0.18s cubic-bezier(0.16, 1, 0.3, 1);
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.4);
            font-family: inherit;
        }
        .btn-log-audit:hover {
            background: linear-gradient(135deg, #0369a1, #0284c7);
            color: #ffffff;
            border-color: #7dd3fc;
            box-shadow: 0 0 18px rgba(56, 189, 248, 0.45);
            transform: translateY(-1px);
        }
        .log-indicator-dot {
            width: 7px;
            height: 7px;
            border-radius: 50%;
            background: #10b981;
            box-shadow: 0 0 7px #10b981;
            display: inline-block;
            animation: pulseDotLive 1.8s infinite ease-in-out;
        }
        @keyframes pulseDotLive {
            0%, 100% { opacity: 1; transform: scale(1); }
            50% { opacity: 0.55; transform: scale(0.82); }
        }
        .log-header-count-pill {
            background: rgba(56, 189, 248, 0.18);
            color: #7dd3fc;
            border: 1px solid rgba(56, 189, 248, 0.35);
            border-radius: 9999px;
            padding: 1px 7px;
            font-size: 0.78em;
            font-family: monospace;
            font-weight: 800;
        }

        /* Interactive Toast Upgrade */
        #toast {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 10px;
            background: #0f172a;
            color: #f8fafc;
            border: 1px solid rgba(56, 189, 248, 0.5);
            box-shadow: 0 12px 30px rgba(0, 0, 0, 0.75), 0 0 20px rgba(2, 132, 199, 0.25);
            padding: 10px 16px;
            border-radius: 8px;
            z-index: 999998;
        }
        .toast-undo-btn {
            background: rgba(239, 68, 68, 0.2);
            color: #fca5a5;
            border: 1px solid rgba(239, 68, 68, 0.5);
            border-radius: 5px;
            padding: 3px 9px;
            font-size: 0.85em;
            font-weight: 800;
            cursor: pointer;
            font-family: monospace;
            transition: all 0.15s ease;
        }
        .toast-undo-btn:hover {
            background: #ef4444;
            color: #ffffff;
        }

        /* FIXED VIEWPORT PRO AUDIT LOG MODAL */
        #log-modal {
            position: fixed !important;
            top: 0 !important;
            left: 0 !important;
            width: 100vw !important;
            height: 100vh !important;
            z-index: 999999 !important;
            display: none;
            justify-content: center !important;
            align-items: center !important;
            background: rgba(2, 6, 23, 0.86) !important;
            backdrop-filter: blur(10px) !important;
            -webkit-backdrop-filter: blur(10px) !important;
            padding: 16px;
            box-sizing: border-box;
        }
        #log-modal.active {
            display: flex !important;
        }
        .log-modal-card {
            background: #0b1120;
            border: 1px solid rgba(56, 189, 248, 0.38);
            border-top: 3px solid #0ea5e9;
            border-radius: 14px;
            padding: 22px 24px;
            max-width: 780px;
            width: 100%;
            max-height: 88vh;
            display: flex;
            flex-direction: column;
            position: relative;
            box-shadow: 0 25px 65px rgba(0, 0, 0, 0.92), 0 0 40px rgba(14, 165, 233, 0.18);
            animation: modalPopIn 0.2s cubic-bezier(0.16, 1, 0.3, 1);
            box-sizing: border-box;
        }
        @keyframes modalPopIn {
            0% { opacity: 0; transform: scale(0.95) translateY(10px); }
            100% { opacity: 1; transform: scale(1) translateY(0); }
        }
        .log-modal-header {
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            margin-bottom: 14px;
            padding-bottom: 14px;
            border-bottom: 1px solid #1e293b;
            gap: 12px;
        }
        .log-modal-title-group {
            display: flex;
            flex-direction: column;
            gap: 6px;
        }
        .log-modal-title {
            font-size: 1.12em;
            font-weight: 800;
            color: #f8fafc;
            display: flex;
            align-items: center;
            gap: 9px;
            margin: 0;
            letter-spacing: 0.01em;
        }
        .log-title-icon {
            color: #38bdf8;
            display: inline-flex;
        }
        .log-operator-pills {
            display: flex;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
        }
        .log-badge-op {
            background: rgba(56, 189, 248, 0.12);
            border: 1px solid rgba(56, 189, 248, 0.35);
            color: #7dd3fc;
            font-size: 0.72em;
            padding: 2px 8px;
            border-radius: 4px;
            font-family: monospace;
            font-weight: 700;
        }
        .log-badge-ip {
            background: rgba(16, 185, 129, 0.12);
            border: 1px solid rgba(16, 185, 129, 0.38);
            color: #6ee7b7;
            font-size: 0.72em;
            padding: 2px 8px;
            border-radius: 4px;
            font-family: monospace;
            font-weight: 700;
        }
        .log-header-controls {
            display: flex;
            align-items: center;
            gap: 8px;
            flex-shrink: 0;
        }
        .log-btn-clear {
            background: rgba(239, 68, 68, 0.12);
            color: #fca5a5;
            border: 1px solid rgba(239, 68, 68, 0.35);
            padding: 6px 12px;
            border-radius: 6px;
            font-size: 0.76em;
            font-weight: 700;
            cursor: pointer;
            display: inline-flex;
            align-items: center;
            gap: 5px;
            transition: all 0.15s ease;
        }
        .log-btn-clear:hover {
            background: #dc2626;
            color: #ffffff;
            border-color: #ef4444;
        }
        .log-btn-close {
            background: rgba(30, 41, 59, 0.85);
            color: #94a3b8;
            border: 1px solid #334155;
            width: 32px;
            height: 32px;
            border-radius: 8px;
            display: flex;
            align-items: center;
            justify-content: center;
            cursor: pointer;
            transition: all 0.15s ease;
        }
        .log-btn-close:hover {
            background: #f8fafc;
            color: #0f172a;
            border-color: #f8fafc;
        }

        /* Log Summary Counters Grid */
        .log-stats-strip {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 8px;
            margin-bottom: 12px;
        }
        .log-stat-card {
            background: #0f172a;
            border: 1px solid #1e293b;
            border-radius: 8px;
            padding: 9px 10px;
            text-align: center;
        }
        .log-stat-card .lbl {
            font-size: 0.67em;
            color: #94a3b8;
            font-weight: 700;
            letter-spacing: 0.05em;
            text-transform: uppercase;
        }
        .log-stat-card .num {
            font-size: 1.15em;
            font-weight: 800;
            margin-top: 2px;
            font-family: monospace;
        }

        /* Log Filter Chips & Search */
        .log-toolbar-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
            margin-bottom: 12px;
            flex-wrap: wrap;
        }
        .log-filters-bar {
            display: flex;
            align-items: center;
            gap: 6px;
            flex-wrap: wrap;
        }
        .log-filter-chip {
            background: #0f172a;
            color: #94a3b8;
            border: 1px solid #1e293b;
            padding: 5px 11px;
            border-radius: 6px;
            font-size: 0.73em;
            font-weight: 700;
            cursor: pointer;
            transition: all 0.15s ease;
        }
        .log-filter-chip:hover {
            color: #e2e8f0;
            border-color: #334155;
        }
        .log-filter-chip.active {
            background: #0284c7;
            color: #ffffff;
            border-color: #38bdf8;
            box-shadow: 0 0 12px rgba(2, 132, 199, 0.45);
        }
        .log-search-input {
            background: #0f172a;
            color: #e2e8f0;
            border: 1px solid #1e293b;
            border-radius: 6px;
            padding: 5px 10px;
            font-size: 0.76em;
            width: 210px;
            outline: none;
            transition: border-color 0.15s ease;
        }
        .log-search-input:focus {
            border-color: #38bdf8;
        }
        .log-search-input::placeholder {
            color: #64748b;
        }

        /* Log Feed List */
        .log-modal-list {
            flex: 1;
            overflow-y: auto;
            display: flex;
            flex-direction: column;
            gap: 8px;
            padding-right: 4px;
            min-height: 160px;
            max-height: 46vh;
        }
        .log-modal-list::-webkit-scrollbar {
            width: 6px;
        }
        .log-modal-list::-webkit-scrollbar-track {
            background: #0f172a;
            border-radius: 4px;
        }
        .log-modal-list::-webkit-scrollbar-thumb {
            background: #334155;
            border-radius: 4px;
        }
        .log-modal-list::-webkit-scrollbar-thumb:hover {
            background: #475569;
        }
        .log-item-row {
            background: #0f172a;
            border: 1px solid #1e293b;
            border-left: 3px solid #38bdf8;
            border-radius: 8px;
            padding: 10px 14px;
            display: flex;
            flex-direction: column;
            gap: 5px;
            font-size: 0.82em;
            transition: background 0.15s ease;
        }
        .log-item-row:hover {
            background: #131d35;
        }
        .log-item-row.action-delete {
            border-left-color: #ef4444;
        }
        .log-item-row.action-restore {
            border-left-color: #10b981;
        }
        .log-item-row.action-update {
            border-left-color: #38bdf8;
        }
        .log-item-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .log-item-action-badge {
            font-weight: 800;
            font-size: 0.78em;
            padding: 2px 7px;
            border-radius: 4px;
            font-family: monospace;
            display: inline-flex;
            align-items: center;
            gap: 4px;
        }
        .action-badge-delete {
            background: rgba(239, 68, 68, 0.14);
            color: #fca5a5;
            border: 1px solid rgba(239, 68, 68, 0.4);
        }
        .action-badge-restore {
            background: rgba(16, 185, 129, 0.14);
            color: #6ee7b7;
            border: 1px solid rgba(16, 185, 129, 0.4);
        }
        .action-badge-update {
            background: rgba(56, 189, 248, 0.14);
            color: #7dd3fc;
            border: 1px solid rgba(56, 189, 248, 0.4);
        }
        .action-badge-other {
            background: rgba(245, 158, 11, 0.14);
            color: #fcd34d;
            border: 1px solid rgba(245, 158, 11, 0.4);
        }
        .log-item-time {
            color: #64748b;
            font-size: 0.74em;
            font-family: monospace;
        }
        .log-item-details {
            color: #e2e8f0;
            line-height: 1.45;
            font-size: 0.88em;
        }
        .log-item-meta {
            display: flex;
            gap: 14px;
            color: #94a3b8;
            font-size: 0.73em;
            font-family: monospace;
            margin-top: 2px;
            border-top: 1px solid rgba(30, 41, 59, 0.6);
            padding-top: 4px;
            flex-wrap: wrap;
        }
        .log-item-meta strong {
            color: #38bdf8;
        }
    """

text = text[:idx_media] + pro_css_block + text[idx_style_end:]
print("1. CSS fixed & upgraded.")

# ---------------------------------------------------------
# 2. UPGRADE HEADER ACTIVITY LOG BUTTON
# ---------------------------------------------------------
header_btn_pattern = r'<button class="btn-log-audit"[^>]*>.*?</button>'
new_header_btn = """<button class="btn-log-audit" onclick="openLogModal()" title="Open Dashboard Activity Log (User: ysf & IP)">
                    <span class="log-indicator-dot"></span>
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/></svg>
                    <span>Activity Log</span>
                    <span class="log-header-count-pill" id="header-log-count">ysf</span>
                </button>"""

text, count_btn = re.subn(header_btn_pattern, new_header_btn, text, count=1, flags=re.DOTALL)
print(f"2. Header button updated ({count_btn}).")

# ---------------------------------------------------------
# 3. UPGRADE SIDEBAR DELETED VAULT + DELETED BANNER
# ---------------------------------------------------------
vault_pattern = r'<!-- DELETED FIXTURES VAULT SECTION -->[\s\S]*?</aside>'
new_vault_html = """<!-- DELETED FIXTURES VAULT SECTION -->
                <div class="sidebar-section-divider"></div>
                <div class="sidebar-deleted-box" id="sidebar-deleted-box">
                    <div class="sidebar-deleted-header">
                        <div class="sidebar-deleted-title-wrap">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
                            <span class="sidebar-deleted-heading">DELETED VAULT</span>
                        </div>
                        <div class="sidebar-deleted-actions-right">
                            <button type="button" id="btn-restore-all-vault" class="sidebar-restore-all-btn" style="display:none;" onclick="restoreAllMatches()" title="Restore all hidden matches">Restore All</button>
                            <span id="sidebar-deleted-count" class="sidebar-deleted-badge">0</span>
                        </div>
                    </div>

                    <label class="sidebar-deleted-toggle-row" for="filter-show-deleted" title="Check to inspect and restore hidden matches inside the main table">
                        <input type="checkbox" id="filter-show-deleted" class="deleted-checkbox" onchange="onDeletedCheckboxChange(event)">
                        <span class="deleted-toggle-label">Show Deleted Only</span>
                    </label>

                    <div class="sidebar-deleted-hint">Matches removed from the table are safely archived below. Restore any match anytime.</div>

                    <div id="sidebar-deleted-list" class="sidebar-deleted-list">
                        <div class="sidebar-deleted-empty">No deleted matches</div>
                    </div>
                </div>
            </aside>"""

text, count_vault = re.subn(vault_pattern, new_vault_html, text, count=1)
print(f"3a. Sidebar Deleted Vault updated ({count_vault}).")

banner_pattern = r'<div id="deleted-mode-banner"[\s\S]*?<div class="table-responsive">'
new_banner_html = """<div id="deleted-mode-banner" class="deleted-mode-banner" style="display:none;">
                    <div class="deleted-banner-left">
                        <span class="deleted-banner-tag">[VAULT MODE]</span>
                        <div>Showing only hidden fixtures. Click <strong>Restore</strong> on any match to move it back to the active table.</div>
                    </div>
                    <button type="button" class="btn-banner-exit-vault" onclick="exitDeletedVaultView()">Back to Active Matches</button>
                </div>
                <div class="table-responsive">"""
text, count_banner = re.subn(banner_pattern, new_banner_html, text, count=1)
print(f"3b. Deleted mode banner updated ({count_banner}).")

# ---------------------------------------------------------
# 4. REPAIR CORRUPTED STATIC TABLE ROWS IN <tbody>
# ---------------------------------------------------------
tbody_start = text.find('<tbody>')
tbody_end = text.find('</tbody>', tbody_start)
assert tbody_start != -1 and tbody_end != -1, "Could not locate tbody"

tbody_block = text[tbody_start:tbody_end]

# Notice every corrupted static button looked like:
# <button type="button" class="btn-action-delete" onclick="deleteMatch('<tr ... </tr>', event)" title="Hide / Delete match from broadcast list">🗑️ Delete</button>
# Wait: because the inner `<tr ...>` had the exact copy of the row before it was wrapped,
# replacing `<button type="button" class="btn-action-delete" onclick="deleteMatch('<tr[\s\S]*?</tr>', event)"[^>]*>.*?</button>`
# with a clean button that uses the match's data-id fixes the duplication completely!

# Let's clean by parsing each outer row cleanly:
# First strip the corrupted delete button altogether:
corrupted_btn_re = re.compile(
    r'<button type="button" class="btn-action-delete" onclick="deleteMatch\(\'<tr[\s\S]*?</tr>\', event\)"[^>]*>[\s\S]*?</button>'
)
clean_tbody, stripped_count = corrupted_btn_re.subn('', tbody_block)
print(f"4a. Stripped {stripped_count} corrupted delete buttons from static tbody.")

# Now inject a clean SVG Delete button into each static <tr ... data-id="...">
DELETE_BTN_SVG = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>'

def inject_clean_delete_btn(m):
    row_html = m.group(0)
    row_id = m.group(1)
    if 'btn-action-delete' in row_html:
        return row_html
    del_btn = f'<button type="button" class="btn-action-delete" onclick="deleteMatch(\'{row_id}\', event)" title="Hide match to Deleted Vault">{DELETE_BTN_SVG} Delete</button>'
    subrow_re = re.compile(r'(<div class="banner-actions-subrow">[\s\S]*?)(</div>)')
    return subrow_re.sub(lambda sm: f"{sm.group(1).rstrip()}{del_btn}{sm.group(2)}", row_html, count=1)

clean_row_re = re.compile(r'<tr\s+[^>]*data-id="((?:today|tomorrow)_[^"]+)"[^>]*>[\s\S]*?</tr>')
clean_tbody, injected_count = clean_row_re.subn(inject_clean_delete_btn, clean_tbody)
print(f"4b. Injected clean delete buttons into {injected_count} static rows.")

text = text[:tbody_start] + clean_tbody + text[tbody_end:]

# ---------------------------------------------------------
# 5. REPLACE CORRUPTED #log-modal HTML CLEANLY (ZERO DUPLICATES)
# ---------------------------------------------------------
log_modal_start = text.find('<!-- Audit Log Modal')
toast_comment = text.find('<!-- Toast Notification', log_modal_start)
assert log_modal_start != -1 and toast_comment != -1, "Could not find log modal markers"

clean_log_modal_html = """<!-- Audit Log Modal (User: ysf & Client IP Tracking) -->
    <div id="log-modal" onclick="closeLogModal(event)">
        <div class="log-modal-card" onclick="event.stopPropagation()">
            <div class="log-modal-header">
                <div class="log-modal-title-group">
                    <h3 class="log-modal-title">
                        <span class="log-title-icon">
                            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
                        </span>
                        <span>DASHBOARD ACTIVITY LOG</span>
                    </h3>
                    <div class="log-operator-pills">
                        <span class="log-badge-op">USER: ysf</span>
                        <span id="log-modal-ip-pill" class="log-badge-ip">IP: Detecting...</span>
                        <span class="log-badge-op" style="color:#a5b4fc; border-color:rgba(99,102,241,0.45); background:rgba(99,102,241,0.12);">STATUS: LIVE</span>
                    </div>
                </div>
                <div class="log-header-controls">
                    <button type="button" class="log-btn-clear" onclick="clearActivityLogs()" title="Clear local and server activity logs">
                        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
                        Clear Logs
                    </button>
                    <button type="button" class="log-btn-close" onclick="closeLogModal()" title="Close modal">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                    </button>
                </div>
            </div>

            <!-- Telemetry Stat Cards -->
            <div class="log-stats-strip">
                <div class="log-stat-card">
                    <div class="lbl">Total Events</div>
                    <div class="num" id="log-stat-total" style="color:#38bdf8;">0</div>
                </div>
                <div class="log-stat-card">
                    <div class="lbl">Deleted</div>
                    <div class="num" id="log-stat-deleted" style="color:#f87171;">0</div>
                </div>
                <div class="log-stat-card">
                    <div class="lbl">Restored</div>
                    <div class="num" id="log-stat-restored" style="color:#34d399;">0</div>
                </div>
                <div class="log-stat-card">
                    <div class="lbl">Sync Updates</div>
                    <div class="num" id="log-stat-updates" style="color:#fbbf24;">0</div>
                </div>
            </div>

            <!-- Filter & Search Bar -->
            <div class="log-toolbar-row">
                <div class="log-filters-bar">
                    <button type="button" class="log-filter-chip active" id="chip-filter-ALL" onclick="filterLogFeed('ALL')">All Events</button>
                    <button type="button" class="log-filter-chip" id="chip-filter-DELETE" onclick="filterLogFeed('DELETE')">Deletions</button>
                    <button type="button" class="log-filter-chip" id="chip-filter-RESTORE" onclick="filterLogFeed('RESTORE')">Restorations</button>
                    <button type="button" class="log-filter-chip" id="chip-filter-UPDATE" onclick="filterLogFeed('UPDATE')">Syncs</button>
                </div>
                <input type="text" id="log-search-input" class="log-search-input" placeholder="Search match, action, or IP..." oninput="renderActivityLogs()">
            </div>

            <div class="log-modal-list" id="log-modal-list">
                <div style="text-align:center; color:#64748b; padding:24px; font-style:italic;">No logged actions recorded yet.</div>
            </div>
        </div>
    </div>

    """

text = text[:log_modal_start] + clean_log_modal_html + text[toast_comment:]
print("5. Clean #log-modal HTML replaced.")

# ---------------------------------------------------------
# 6. UPGRADE JS: DELETED VAULT + UNDO TOAST + PRO AUDIT LOG
# ---------------------------------------------------------
js_start = "// DELETED MATCHES MANAGEMENT & LOCALSTORAGE"
js_end = "// Toast feedback"
idx_j1 = text.find(js_start)
idx_j2 = text.find(js_end, idx_j1)
assert idx_j1 != -1 and idx_j2 != -1, "Could not find JS section markers"

pro_js_block = """// DELETED MATCHES MANAGEMENT & LOCALSTORAGE
        // ==========================================
        const DELETED_MATCHES_STORAGE_KEY = 'flix_dashboard_deleted_matches';
        const DELETED_META_STORAGE_KEY = 'flix_dashboard_deleted_meta';
        let showDeletedOnly = false;
        let currentLogFilter = 'ALL';
        let toastTimer = null;

        const SVG_TRASH_SM = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>';
        const SVG_RESTORE_SM = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/></svg>';

        function getDeletedMatchIds() {
            try {
                const stored = localStorage.getItem(DELETED_MATCHES_STORAGE_KEY);
                return stored ? new Set(JSON.parse(stored)) : new Set();
            } catch (e) {
                return new Set();
            }
        }

        function getDeletedMatchMetaMap() {
            try {
                const stored = localStorage.getItem(DELETED_META_STORAGE_KEY);
                return stored ? JSON.parse(stored) : {};
            } catch (e) {
                return {};
            }
        }

        function saveDeletedMatchIds(deletedSet, metaMap = null) {
            try {
                localStorage.setItem(DELETED_MATCHES_STORAGE_KEY, JSON.stringify(Array.from(deletedSet)));
                if (metaMap !== null) {
                    localStorage.setItem(DELETED_META_STORAGE_KEY, JSON.stringify(metaMap));
                }
            } catch (e) {
                console.warn('Could not save deleted matches to localStorage:', e);
            }
            renderSidebarDeletedList();
        }

        function isMatchDeleted(matchId) {
            if (!matchId) return false;
            return getDeletedMatchIds().has(matchId);
        }

        function extractMatchInfo(matchId) {
            let matchTitle = '';
            let league = '';
            let time = '';
            const m = MATCHES_DATA[matchId];
            if (m) {
                matchTitle = `${m.home_team || 'Home'} vs ${m.away_team || 'Away'}`;
                league = m.league || '';
                time = m.morocco_time ? `${m.morocco_time} GMT` : '';
            } else {
                const rowEl = document.querySelector(`tr[data-id="${matchId}"]`);
                if (rowEl) {
                    const titles = Array.from(rowEl.querySelectorAll('.team-title')).map(t => t.textContent.trim());
                    if (titles.length >= 2) matchTitle = `${titles[0]} vs ${titles[1]}`;
                    league = rowEl.getAttribute('data-league') || '';
                }
            }
            if (!matchTitle) {
                const metaMap = getDeletedMatchMetaMap();
                if (metaMap[matchId]) return metaMap[matchId];
                matchTitle = matchId;
            }
            return { matchTitle, league, time };
        }

        function pulseDeletedVaultBox() {
            const box = document.getElementById('sidebar-deleted-box');
            if (!box) return;
            box.classList.remove('vault-pulse');
            void box.offsetWidth;
            box.classList.add('vault-pulse');
            setTimeout(() => box.classList.remove('vault-pulse'), 1400);
        }

        function renderSidebarDeletedList() {
            const deletedIds = getDeletedMatchIds();
            const metaMap = getDeletedMatchMetaMap();
            const badgeEl = document.getElementById('sidebar-deleted-count');
            const listEl = document.getElementById('sidebar-deleted-list');
            const restoreAllBtn = document.getElementById('btn-restore-all-vault');

            if (badgeEl) {
                badgeEl.textContent = deletedIds.size;
                badgeEl.classList.toggle('badge-has-deleted', deletedIds.size > 0);
            }
            if (restoreAllBtn) {
                restoreAllBtn.style.display = deletedIds.size > 0 ? 'inline-block' : 'none';
            }

            if (!listEl) return;

            if (deletedIds.size === 0) {
                listEl.innerHTML = '<div class="sidebar-deleted-empty">No deleted matches</div>';
                return;
            }

            let html = '';
            deletedIds.forEach(id => {
                const info = metaMap[id] || extractMatchInfo(id);
                const meta = [info.league, info.time].filter(Boolean).join(' • ') || 'Archived fixture';
                const safeTitle = (info.matchTitle || id).replace(/"/g, '&quot;');
                const safeId = id.replace(/'/g, "\\'");

                html += `
                <div class="sidebar-deleted-item" data-id="${id}">
                    <div class="sidebar-deleted-info">
                        <span class="sidebar-deleted-name" title="${safeTitle}">${info.matchTitle}</span>
                        <span class="sidebar-deleted-meta">${meta}</span>
                    </div>
                    <button type="button" class="sidebar-quick-restore-btn" onclick="restoreMatch('${safeId}', event)" title="Restore match to active table">${SVG_RESTORE_SM} Restore</button>
                </div>`;
            });
            listEl.innerHTML = html;
        }

        function deleteMatch(matchId, event) {
            if (event) {
                event.preventDefault();
                event.stopPropagation();
            }
            if (!matchId) return;

            const info = extractMatchInfo(matchId);
            const deletedSet = getDeletedMatchIds();
            deletedSet.add(matchId);

            const metaMap = getDeletedMatchMetaMap();
            metaMap[matchId] = info;
            saveDeletedMatchIds(deletedSet, metaMap);

            // Log the action with client IP and username 'ysf'
            recordActivityLog('DELETE_MATCH', `Hidden fixture [${info.matchTitle}] moved to Deleted Vault`);

            pulseDeletedVaultBox();
            showToastWithUndo(`Hidden "${info.matchTitle}" -> Deleted Vault`, matchId);

            const rowEl = document.querySelector(`tr[data-id="${matchId}"]`);
            if (rowEl && !showDeletedOnly) {
                rowEl.classList.add('row-fade-out');
                setTimeout(() => {
                    rowEl.classList.remove('row-fade-out');
                    filterLeagues();
                }, 190);
            } else {
                filterLeagues();
            }
        }

        function restoreMatch(matchId, event) {
            if (event) {
                event.preventDefault();
                event.stopPropagation();
            }
            if (!matchId) return;

            const info = extractMatchInfo(matchId);
            const deletedSet = getDeletedMatchIds();
            deletedSet.delete(matchId);

            const metaMap = getDeletedMatchMetaMap();
            delete metaMap[matchId];
            saveDeletedMatchIds(deletedSet, metaMap);

            recordActivityLog('RESTORE_MATCH', `Restored fixture [${info.matchTitle}] back to active broadcast table`);

            showToast(`Restored "${info.matchTitle}" to active broadcast.`);
            filterLeagues();
        }

        function restoreAllMatches() {
            const deletedSet = getDeletedMatchIds();
            const count = deletedSet.size;
            if (count === 0) return;

            saveDeletedMatchIds(new Set(), {});
            recordActivityLog('RESTORE_MATCH', `Restored all ${count} hidden fixtures from Deleted Vault`);

            if (showDeletedOnly) {
                const checkbox = document.getElementById('filter-show-deleted');
                if (checkbox) checkbox.checked = false;
                showDeletedOnly = false;
                const banner = document.getElementById('deleted-mode-banner');
                if (banner) banner.style.display = 'none';
            }

            showToast(`Restored all ${count} matches to active broadcast.`);
            filterLeagues();
        }

        function exitDeletedVaultView() {
            const checkbox = document.getElementById('filter-show-deleted');
            if (checkbox) {
                checkbox.checked = false;
                onDeletedCheckboxChange({ target: checkbox });
            }
        }

        function toggleDeletedSection() {
            const checkbox = document.getElementById('filter-show-deleted');
            if (checkbox) {
                checkbox.checked = !checkbox.checked;
                onDeletedCheckboxChange({ target: checkbox });
            }
        }

        function onDeletedCheckboxChange(event) {
            if (event && event.stopPropagation) event.stopPropagation();
            const checkbox = document.getElementById('filter-show-deleted');
            showDeletedOnly = Boolean(checkbox && checkbox.checked);

            const banner = document.getElementById('deleted-mode-banner');
            if (banner) {
                banner.style.display = showDeletedOnly ? 'flex' : 'none';
            }

            if (showDeletedOnly) {
                showToast('Deleted Vault view active: showing hidden fixtures.');
            } else {
                showToast('Active broadcast view restored.');
            }

            filterLeagues();
        }

        // ==========================================
        // AUDIT LOG SYSTEM (USER: ysf & CLIENT IP)
        // ==========================================
        const ACTIVITY_LOGS_STORAGE_KEY = 'flix_dashboard_activity_logs';
        let cachedClientIp = null;

        async function detectClientIp() {
            if (cachedClientIp && cachedClientIp !== '127.0.0.1') return cachedClientIp;
            try {
                const res = await fetch('/api/my-ip', { cache: 'no-cache' });
                if (res.ok) {
                    const data = await res.json();
                    if (data && data.ip) {
                        cachedClientIp = data.ip;
                        const pill = document.getElementById('log-modal-ip-pill');
                        if (pill) pill.textContent = `IP: ${cachedClientIp}`;
                        return cachedClientIp;
                    }
                }
            } catch (e) {}

            try {
                const res = await fetch('https://api.ipify.org?format=json', { cache: 'no-cache' });
                if (res.ok) {
                    const data = await res.json();
                    if (data && data.ip) {
                        cachedClientIp = data.ip;
                        const pill = document.getElementById('log-modal-ip-pill');
                        if (pill) pill.textContent = `IP: ${cachedClientIp}`;
                        return cachedClientIp;
                    }
                }
            } catch (e2) {}

            cachedClientIp = '127.0.0.1';
            const pill = document.getElementById('log-modal-ip-pill');
            if (pill) pill.textContent = `IP: ${cachedClientIp}`;
            return cachedClientIp;
        }

        async function recordActivityLog(action, details) {
            const ip = await detectClientIp();
            const nowIso = new Date().toISOString();
            const entry = {
                id: 'log_' + Date.now() + '_' + Math.random().toString(36).substr(2, 4),
                timestamp: nowIso,
                user: 'ysf',
                ip: ip || '127.0.0.1',
                action: action,
                details: details
            };

            // 1. Store in localStorage
            try {
                const stored = localStorage.getItem(ACTIVITY_LOGS_STORAGE_KEY);
                let logs = stored ? JSON.parse(stored) : [];
                logs.unshift(entry);
                if (logs.length > 200) logs = logs.slice(0, 200);
                localStorage.setItem(ACTIVITY_LOGS_STORAGE_KEY, JSON.stringify(logs));
            } catch (e) {
                console.warn('Could not save log to localStorage:', e);
            }

            // 2. Send to /api/logs for server persistence
            try {
                fetch('/api/logs', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(entry)
                }).catch(() => {});
            } catch (netErr) {}

            renderActivityLogs();
        }

        async function fetchAllActivityLogs() {
            let localLogs = [];
            try {
                const stored = localStorage.getItem(ACTIVITY_LOGS_STORAGE_KEY);
                if (stored) localLogs = JSON.parse(stored);
            } catch (e) {}

            let serverLogs = [];
            try {
                const res = await fetch('/api/logs?t=' + Date.now(), { cache: 'no-cache' });
                if (res.ok) {
                    const data = await res.json();
                    if (data && Array.isArray(data.logs)) {
                        serverLogs = data.logs;
                    }
                }
            } catch (e) {}

            const combinedMap = new Map();
            [...serverLogs, ...localLogs].forEach(log => {
                const key = log.id || `${log.timestamp}_${log.action}`;
                if (!combinedMap.has(key)) combinedMap.set(key, log);
            });

            return Array.from(combinedMap.values()).sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
        }

        function filterLogFeed(filterType) {
            currentLogFilter = filterType || 'ALL';
            document.querySelectorAll('.log-filter-chip').forEach(chip => {
                chip.classList.toggle('active', chip.id === `chip-filter-${currentLogFilter}`);
            });
            renderActivityLogs();
        }

        async function renderActivityLogs() {
            const listContainer = document.getElementById('log-modal-list');
            const headerPill = document.getElementById('header-log-count');
            const allLogs = await fetchAllActivityLogs();

            if (headerPill) {
                headerPill.textContent = allLogs.length > 0 ? `ysf | ${allLogs.length}` : 'ysf';
            }

            if (!listContainer) return;

            let totalCount = allLogs.length;
            let delCount = 0;
            let restCount = 0;
            let updCount = 0;

            allLogs.forEach(l => {
                const a = (l.action || '').toUpperCase();
                if (a.includes('DELETE')) delCount++;
                else if (a.includes('RESTORE')) restCount++;
                else if (a.includes('UPDATE')) updCount++;
            });

            const statTotal = document.getElementById('log-stat-total');
            const statDel = document.getElementById('log-stat-deleted');
            const statRest = document.getElementById('log-stat-restored');
            const statUpd = document.getElementById('log-stat-updates');

            if (statTotal) statTotal.textContent = totalCount;
            if (statDel) statDel.textContent = delCount;
            if (statRest) statRest.textContent = restCount;
            if (statUpd) statUpd.textContent = updCount;

            let filteredLogs = allLogs;
            if (currentLogFilter === 'DELETE') {
                filteredLogs = allLogs.filter(l => (l.action || '').toUpperCase().includes('DELETE'));
            } else if (currentLogFilter === 'RESTORE') {
                filteredLogs = allLogs.filter(l => (l.action || '').toUpperCase().includes('RESTORE'));
            } else if (currentLogFilter === 'UPDATE') {
                filteredLogs = allLogs.filter(l => (l.action || '').toUpperCase().includes('UPDATE'));
            }

            const searchInput = document.getElementById('log-search-input');
            const query = searchInput ? searchInput.value.trim().toLowerCase() : '';
            if (query) {
                filteredLogs = filteredLogs.filter(l => {
                    const hay = `${l.action || ''} ${l.details || ''} ${l.ip || ''} ${l.user || ''}`.toLowerCase();
                    return hay.includes(query);
                });
            }

            if (!filteredLogs || filteredLogs.length === 0) {
                listContainer.innerHTML = '<div style="text-align:center; color:#64748b; padding:28px; font-style:italic;">No logged events match the current filter.</div>';
                return;
            }

            listContainer.innerHTML = filteredLogs.map(l => {
                const act = (l.action || 'ACTION').toUpperCase();
                let badgeClass = 'action-badge-other';
                let rowClass = '';

                if (act.includes('DELETE')) {
                    badgeClass = 'action-badge-delete';
                    rowClass = 'action-delete';
                } else if (act.includes('RESTORE')) {
                    badgeClass = 'action-badge-restore';
                    rowClass = 'action-restore';
                } else if (act.includes('UPDATE')) {
                    badgeClass = 'action-badge-update';
                    rowClass = 'action-update';
                }

                let timeStr = 'Just now';
                if (l.timestamp) {
                    try {
                        const d = new Date(l.timestamp);
                        timeStr = d.toLocaleDateString() + ' ' + d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
                    } catch (e) {}
                }

                return `
                <div class="log-item-row ${rowClass}">
                    <div class="log-item-top">
                        <span class="log-item-action-badge ${badgeClass}">[${act}]</span>
                        <span class="log-item-time">${timeStr}</span>
                    </div>
                    <div class="log-item-details">${l.details || ''}</div>
                    <div class="log-item-meta">
                        <span>OPERATOR: <strong>${l.user || 'ysf'}</strong></span>
                        <span>IP: <strong>${l.ip || '127.0.0.1'}</strong></span>
                        <span>EVENT: <code style="color:#64748b;">${(l.id || '').slice(0, 14)}</code></span>
                    </div>
                </div>`;
            }).join('');
        }

        async function openLogModal() {
            const modal = document.getElementById('log-modal');
            if (modal) {
                modal.classList.add('active');
                document.body.style.overflow = 'hidden';
                detectClientIp();
                await renderActivityLogs();
            }
        }

        function closeLogModal(e) {
            if (!e || e.target.id === 'log-modal' || e.target.closest('.log-btn-close')) {
                const modal = document.getElementById('log-modal');
                if (modal) {
                    modal.classList.remove('active');
                    document.body.style.overflow = '';
                }
            }
        }

        document.addEventListener('keydown', function(e) {
            if (e.key === 'Escape') {
                const logModal = document.getElementById('log-modal');
                if (logModal && logModal.classList.contains('active')) {
                    closeLogModal();
                }
            }
        });

        async function clearActivityLogs() {
            localStorage.removeItem(ACTIVITY_LOGS_STORAGE_KEY);
            try {
                await fetch('/api/logs', {
                    method: 'DELETE'
                });
            } catch (e) {}
            await recordActivityLog('CLEAR_LOGS', 'Activity log history cleared by operator ysf');
            await renderActivityLogs();
            showToast('Activity logs cleared.');
        }

        """

text = text[:idx_j1] + pro_js_block + text[idx_j2:]
print("6. JS Deleted Vault & Audit Log upgraded.")

# ---------------------------------------------------------
# 7. UPGRADE showToast & ADD showToastWithUndo + UPDATE renderBannerCellHtml + applyUpdatedMatches
# ---------------------------------------------------------
old_toast_fn = """        // Toast feedback
        function showToast(msg) {
            const toast = document.getElementById('toast');
            toast.textContent = msg;
            toast.className = 'show';
            setTimeout(() => { toast.className = toast.className.replace('show', ''); }, 2200);
        }"""

new_toast_fn = """        // Toast feedback
        function showToast(msg) {
            const toast = document.getElementById('toast');
            if (!toast) return;
            if (toastTimer) clearTimeout(toastTimer);
            toast.textContent = msg;
            toast.className = 'show';
            toastTimer = setTimeout(() => { toast.className = ''; }, 2400);
        }

        function showToastWithUndo(msg, matchId) {
            const toast = document.getElementById('toast');
            if (!toast) return;
            if (toastTimer) clearTimeout(toastTimer);
            const safeId = String(matchId).replace(/'/g, "\\'");
            toast.innerHTML = `<span>${msg}</span><button type="button" class="toast-undo-btn" onclick="restoreMatch('${safeId}', event)">UNDO</button>`;
            toast.className = 'show';
            toastTimer = setTimeout(() => { toast.className = ''; }, 4500);
        }"""

if old_toast_fn in text:
    text = text.replace(old_toast_fn, new_toast_fn, 1)
    print("7a. showToastWithUndo added.")

# Update filterLeagues restore button injection to use clean SVG (no emojis)
old_restore_insert = """subrow.insertAdjacentHTML('beforeend', `<button type="button" class="btn-action-restore" onclick="restoreMatch('${matchId}', event)" title="Restore match to active fixtures">↩️ Restore</button>`);"""
new_restore_insert = """subrow.insertAdjacentHTML('beforeend', `<button type="button" class="btn-action-restore" onclick="restoreMatch('${matchId}', event)" title="Restore match to active fixtures">${SVG_RESTORE_SM} Restore</button>`);"""
if old_restore_insert in text:
    text = text.replace(old_restore_insert, new_restore_insert, 1)
    print("7b. filterLeagues restore button SVG updated.")

# Update renderBannerCellHtml delete/restore buttons to use clean SVGs
old_banner_action_expr = """${isMatchDeleted(matchId) ? `<button type="button" class="btn-action-restore" onclick="restoreMatch('${matchId}', event)" title="Restore match to active fixtures">↩️ Restore</button>` : `<button type="button" class="btn-action-delete" onclick="deleteMatch('${matchId}', event)" title="Hide / Delete match">🗑️ Delete</button>`}"""
new_banner_action_expr = """${isMatchDeleted(matchId) ? `<button type="button" class="btn-action-restore" onclick="restoreMatch('${matchId}', event)" title="Restore match to active fixtures">${SVG_RESTORE_SM} Restore</button>` : `<button type="button" class="btn-action-delete" onclick="deleteMatch('${matchId}', event)" title="Hide match to Deleted Vault">${SVG_TRASH_SM} Delete</button>`}"""
if old_banner_action_expr in text:
    text = text.replace(old_banner_action_expr, new_banner_action_expr, 1)
    print("7c. renderBannerCellHtml SVG buttons updated.")

# Preserve m.match_id in applyUpdatedMatches so deleted IDs survive live refreshes!
old_match_id_line = "const matchId = `${day}_${hNorm}_${aNorm}_${idx}`;"
new_match_id_line = "const matchId = m.match_id || `${day}_${hNorm}_${aNorm}_${idx}`;"
if old_match_id_line in text:
    text = text.replace(old_match_id_line, new_match_id_line, 1)
    print("7d. applyUpdatedMatches preserves match_id.")

# Also ensure renderActivityLogs() updates header count on load
old_init_block = """        updateDateHeaders();
        loadInitialMatches();
        renderSidebarDeletedList();
        filterLeagues();
        autoRefreshMatches(true);"""
new_init_block = """        updateDateHeaders();
        loadInitialMatches();
        renderSidebarDeletedList();
        filterLeagues();
        detectClientIp();
        renderActivityLogs();
        autoRefreshMatches(true);"""
if old_init_block in text:
    text = text.replace(old_init_block, new_init_block, 1)
    print("7e. Startup initialization updated.")

with open('index.html', 'w', encoding='utf-8') as f:
    f.write(text)

print("ALL FIXES APPLIED TO index.html!")
