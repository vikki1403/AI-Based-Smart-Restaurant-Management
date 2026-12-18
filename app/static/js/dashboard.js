/**
 * AI-Based Smart Restaurant Management System
 * Client-Side Interactivity, Live Clock & Dynamic Status Handlers
 */

document.addEventListener('DOMContentLoaded', () => {
    initLiveClock();
    initSidebarToggle();
    initTableStatusActions();
    initOrderStatusActions();
    initMenuToggles();
});

/**
 * Live Digital Clock in Topbar
 */
function initLiveClock() {
    const clockElement = document.getElementById('liveClock');
    if (!clockElement) return;

    function updateTime() {
        const now = new Date();
        const timeStr = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
        const dateStr = now.toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' });
        clockElement.innerHTML = `<i class="bi bi-clock me-1 text-warning"></i> ${timeStr} <span class="opacity-50 mx-1">|</span> ${dateStr}`;
    }

    updateTime();
    setInterval(updateTime, 1000);
}

/**
 * Mobile Sidebar Toggle
 */
function initSidebarToggle() {
    const toggleBtn = document.getElementById('sidebarToggleBtn');
    const sidebar = document.querySelector('.app-sidebar');
    
    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            sidebar.classList.toggle('show');
        });

        document.addEventListener('click', (e) => {
            if (window.innerWidth <= 992 && !sidebar.contains(e.target) && e.target !== toggleBtn) {
                sidebar.classList.remove('show');
            }
        });
    }
}

/**
 * Toast Notification System
 */
function showToast(message, isSuccess = true) {
    let toast = document.getElementById('restoToast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'restoToast';
        toast.className = 'resto-toast';
        document.body.appendChild(toast);
    }

    const icon = isSuccess ? 'bi-check-circle-fill text-warning' : 'bi-exclamation-triangle-fill text-danger';
    toast.innerHTML = `<i class="bi ${icon} fs-5"></i> <span>${message}</span>`;
    toast.classList.add('show');

    setTimeout(() => {
        toast.classList.remove('show');
    }, 3200);
}

/**
 * Interactive Table Status Updates
 */
function initTableStatusActions() {
    document.querySelectorAll('[data-table-id]').forEach(element => {
        const select = element.querySelector('.table-status-select');
        if (!select) return;

        select.addEventListener('change', async (e) => {
            const tableId = element.dataset.tableId;
            const newStatus = e.target.value;

            try {
                const response = await fetch(`/api/tables/${tableId}/status`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ status: newStatus })
                });

                const data = await response.json();
                if (data.success) {
                    showToast(`Table ${data.table.table_number} is now ${newStatus}`);
                    // Update visual classes if present
                    element.className = element.className.replace(/status-\w+/g, `status-${newStatus}`);
                } else {
                    showToast(data.error || 'Failed to update table', false);
                }
            } catch (err) {
                showToast('Network error while updating table', false);
            }
        });
    });
}

/**
 * Interactive Order Status Updates
 */
function initOrderStatusActions() {
    document.querySelectorAll('.btn-order-advance').forEach(btn => {
        btn.addEventListener('click', async (e) => {
            const orderId = btn.dataset.orderId;
            const nextStatus = btn.dataset.nextStatus;

            try {
                const response = await fetch(`/api/orders/${orderId}/status`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ status: nextStatus })
                });

                const data = await response.json();
                if (data.success) {
                    showToast(`Order ${data.order.order_code} moved to ${nextStatus}`);
                    setTimeout(() => window.location.reload(), 600);
                } else {
                    showToast('Failed to advance order', false);
                }
            } catch (err) {
                showToast('Error updating order', false);
            }
        });
    });
}

/**
 * Menu Item Availability Toggle
 */
function initMenuToggles() {
    document.querySelectorAll('.menu-avail-switch').forEach(toggle => {
        toggle.addEventListener('change', async (e) => {
            const itemId = toggle.dataset.itemId;
            try {
                const response = await fetch(`/api/menu/${itemId}/toggle`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' }
                });

                const data = await response.json();
                if (data.success) {
                    const statusText = data.item.is_available ? 'Available' : 'Sold Out';
                    showToast(`${data.item.name} marked as ${statusText}`);
                } else {
                    showToast('Failed to update availability', false);
                }
            } catch (err) {
                showToast('Error communicating with server', false);
            }
        });
    });
}

