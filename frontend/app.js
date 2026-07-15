// ============================================================
// Expense Tracker App - Main Application JavaScript
// ============================================================
// This handles everything: navigation, receipt OCR, charts,
// budgets, history... basically the brains of the operation.

const API_BASE = '/api';

// Category config - colors and icons stay consistent everywhere
const CATEGORIES = {
    food: { label: 'Food & Dining', icon: '🍔', color: '#4CAF50' },
    transport: { label: 'Transport', icon: '🚗', color: '#2196F3' },
    shopping: { label: 'Shopping', icon: '🛍️', color: '#FF9800' },
    bills: { label: 'Bills & Utilities', icon: '📱', color: '#9C27B0' },
    entertainment: { label: 'Entertainment', icon: '🎬', color: '#E91E63' },
    other: { label: 'Other', icon: '📦', color: '#607D8B' }
};

// State
let expenses = [];
let budgets = [];
let categoryChart = null;
let trendChart = null;

// ==================== INITIALIZATION ====================
document.addEventListener('DOMContentLoaded', () => {
    initNavigation();
    initUpload();
    initForms();
    initHistory();
    setCurrentMonth();
    loadDashboard();
    loadBudgets();
});

// Set the month label in the header
function setCurrentMonth() {
    const now = new Date();
    document.getElementById('currentMonth').textContent =
        now.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
}

// ==================== NAVIGATION ====================
// Tab navigation - show/hide views, simple as that
function initNavigation() {
    const navItems = document.querySelectorAll('.nav-item');
    navItems.forEach(item => {
        item.addEventListener('click', () => {
            const viewId = item.dataset.view;

            // Update active nav item
            navItems.forEach(n => n.classList.remove('active'));
            item.classList.add('active');

            // Show the right view, hide the rest
            document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
            document.getElementById(`view-${viewId}`).classList.add('active');

            // Refresh data when switching to certain views
            if (viewId === 'dashboard') loadDashboard();
            if (viewId === 'budget') loadBudgets();
            if (viewId === 'history') loadHistory();
        });
    });
}

// ==================== RECEIPT UPLOAD ====================
// Handle file input with capture attribute for camera on mobile
function initUpload() {
    const uploadArea = document.getElementById('uploadArea');
    const receiptInput = document.getElementById('receiptInput');
    const preview = document.getElementById('uploadPreview');
    const clearBtn = document.getElementById('clearUpload');

    // Click to upload
    uploadArea.addEventListener('click', () => receiptInput.click());

    // Drag and drop - desktop users love this
    uploadArea.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadArea.classList.add('dragover');
    });

    uploadArea.addEventListener('dragleave', () => {
        uploadArea.classList.remove('dragover');
    });

    uploadArea.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
        const file = e.dataTransfer.files[0];
        if (file && file.type.startsWith('image/')) {
            handleReceiptFile(file);
        }
    });

    // File selected via input
    receiptInput.addEventListener('change', (e) => {
        const file = e.target.files[0];
        if (file) handleReceiptFile(file);
    });

    // Clear upload
    clearBtn.addEventListener('click', () => {
        preview.hidden = true;
        uploadArea.hidden = false;
        receiptInput.value = '';
    });
}

// Process the receipt image - show preview, send to backend for OCR
async function handleReceiptFile(file) {
    const uploadArea = document.getElementById('uploadArea');
    const preview = document.getElementById('uploadPreview');
    const previewImg = document.getElementById('previewImage');
    const ocrStatus = document.getElementById('ocrStatus');

    // Show preview
    const reader = new FileReader();
    reader.onload = (e) => {
        previewImg.src = e.target.result;
        uploadArea.hidden = true;
        preview.hidden = false;
    };
    reader.readAsDataURL(file);

    // Send to backend for OCR processing
    // the field name 'file' must match the FastAPI parameter name
    ocrStatus.hidden = false;
    try {
        const formData = new FormData();
        formData.append('file', file);

        const response = await fetch(`${API_BASE}/receipts/upload`, {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            const errData = await response.json().catch(() => ({}));
            throw new Error(errData.detail || 'OCR failed');
        }

        const data = await response.json();

        // Pre-fill the manual form with OCR results - magic!
        // user can review and correct before submitting
        if (data.amount) document.getElementById('expenseAmount').value = data.amount;
        if (data.vendor) document.getElementById('expenseVendor').value = data.vendor;
        if (data.category) document.getElementById('expenseCategory').value = data.category;
        if (data.date) document.getElementById('expenseDate').value = data.date;

        showToast('Receipt scanned and saved! Check details below to edit.');

        // refresh dashboard since the receipt was auto-saved
        loadDashboard();
    } catch (err) {
        // OCR might fail - that's fine, user can still type manually
        showToast('Could not read receipt. Please enter details manually.');
        console.warn('OCR error:', err);
    } finally {
        ocrStatus.hidden = true;
    }
}

// ==================== FORMS ====================
function initForms() {
    // Set today's date as default
    document.getElementById('expenseDate').value = new Date().toISOString().split('T')[0];

    // Expense form submission
    document.getElementById('expenseForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        await addExpense();
    });

    // Budget form submission
    document.getElementById('budgetForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        await saveBudget();
    });
}

// Add a new expense - send to backend, refresh dashboard
async function addExpense() {
    const expense = {
        amount: parseFloat(document.getElementById('expenseAmount').value),
        vendor: document.getElementById('expenseVendor').value.trim(),
        category: document.getElementById('expenseCategory').value,
        date: document.getElementById('expenseDate').value,
        notes: document.getElementById('expenseNotes').value.trim() || null
    };

    try {
        const response = await fetch(`${API_BASE}/expenses`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(expense)
        });

        if (!response.ok) throw new Error('Failed to add expense');

        // Reset form
        document.getElementById('expenseForm').reset();
        document.getElementById('expenseDate').value = new Date().toISOString().split('T')[0];

        // Clear upload preview if shown
        document.getElementById('uploadPreview').hidden = true;
        document.getElementById('uploadArea').hidden = false;

        showToast('Expense added!');

        // Auto-refresh dashboard when adding expenses - keeps things current
        loadDashboard();
    } catch (err) {
        showToast('Failed to add expense. Try again.');
        console.error('Add expense error:', err);
    }
}

// ==================== DASHBOARD ====================
// loads both the summary (current month stats) and trends (multi-month for line chart)
async function loadDashboard() {
    try {
        // fetch summary and trends in parallel - faster than sequential
        const [summaryRes, trendsRes, expensesRes] = await Promise.all([
            fetch(`${API_BASE}/dashboard/summary`),
            fetch(`${API_BASE}/dashboard/trends`),
            fetch(`${API_BASE}/expenses`)
        ]);

        if (!summaryRes.ok) throw new Error('Failed to load summary');

        const summary = await summaryRes.json();
        const trends = trendsRes.ok ? await trendsRes.json() : { monthly_totals: [] };
        const expenseData = expensesRes.ok ? await expensesRes.json() : { expenses: [] };

        // Update monthly total - the big scary number
        document.getElementById('monthlyTotal').textContent = formatCurrency(summary.total_spent || 0);
        document.getElementById('transactionCount').textContent =
            `${summary.expense_count || 0} transaction${(summary.expense_count || 0) !== 1 ? 's' : ''}`;

        // Build category map from the summary's by_category array
        // backend returns [{category, total, count}, ...]
        const byCategoryMap = {};
        (summary.by_category || []).forEach(item => {
            byCategoryMap[item.category] = item.total;
        });

        // Render charts
        renderCategoryChart(byCategoryMap);
        renderTrendChart(trends.monthly_totals || []);

        // Render recent transactions (last 5 from the expenses list)
        const recentExpenses = (expenseData.expenses || []).slice(0, 5);
        renderRecentTransactions(recentExpenses);
    } catch (err) {
        console.error('Dashboard load error:', err);
        // Show empty state if API isn't available yet
        document.getElementById('monthlyTotal').textContent = '$0.00';
        document.getElementById('transactionCount').textContent = '0 transactions';
    }
}

// chart animations make the data feel alive, not just static numbers
function renderCategoryChart(byCategory) {
    const ctx = document.getElementById('categoryChart').getContext('2d');
    const labels = [];
    const data = [];
    const colors = [];

    Object.entries(byCategory).forEach(([cat, amount]) => {
        if (CATEGORIES[cat] && amount > 0) {
            labels.push(CATEGORIES[cat].label);
            data.push(amount);
            colors.push(CATEGORIES[cat].color);
        }
    });

    // Destroy old chart if it exists
    if (categoryChart) categoryChart.destroy();

    if (data.length === 0) {
        // Show empty state for chart
        const legend = document.getElementById('categoryLegend');
        legend.innerHTML = '<span class="empty-state" style="padding:10px">No data yet</span>';
        return;
    }

    categoryChart = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels,
            datasets: [{
                data,
                backgroundColor: colors,
                borderColor: '#16213e',
                borderWidth: 3,
                hoverBorderWidth: 0,
                hoverOffset: 8
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '65%',
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: '#1a1a2e',
                    titleColor: '#fff',
                    bodyColor: '#a0a0b0',
                    borderColor: '#2a2a4a',
                    borderWidth: 1,
                    cornerRadius: 8,
                    padding: 10,
                    callbacks: {
                        label: (context) => ` ${context.label}: ${formatCurrency(context.raw)}`
                    }
                }
            },
            animation: {
                animateRotate: true,
                duration: 800,
                easing: 'easeOutQuart'
            }
        }
    });

    // Render custom legend
    const legend = document.getElementById('categoryLegend');
    legend.innerHTML = labels.map((label, i) =>
        `<div class="legend-item">
            <span class="legend-dot" style="background:${colors[i]}"></span>
            <span>${label}</span>
        </div>`
    ).join('');
}

// trends chart uses monthly_totals from /api/dashboard/trends
// each item has { month: "2026-07", total: 450.00, count: 12 }
function renderTrendChart(monthlyTotals) {
    const ctx = document.getElementById('trendChart').getContext('2d');

    // Destroy old chart if it exists
    if (trendChart) trendChart.destroy();

    if (!monthlyTotals.length) return;

    const labels = monthlyTotals.map(d => {
        // month is "YYYY-MM" format, parse it for nice display
        const [year, month] = d.month.split('-');
        const date = new Date(parseInt(year), parseInt(month) - 1);
        return date.toLocaleDateString('en-US', { month: 'short', year: '2-digit' });
    });
    const data = monthlyTotals.map(d => d.total);

    trendChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels,
            datasets: [{
                data,
                borderColor: '#6c63ff',
                backgroundColor: 'rgba(108, 99, 255, 0.1)',
                borderWidth: 2.5,
                fill: true,
                tension: 0.4,
                pointBackgroundColor: '#6c63ff',
                pointBorderColor: '#16213e',
                pointBorderWidth: 2,
                pointRadius: 3,
                pointHoverRadius: 6
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: '#1a1a2e',
                    titleColor: '#fff',
                    bodyColor: '#a0a0b0',
                    borderColor: '#2a2a4a',
                    borderWidth: 1,
                    cornerRadius: 8,
                    callbacks: {
                        label: (context) => ` Spent: ${formatCurrency(context.raw)}`
                    }
                }
            },
            scales: {
                x: {
                    grid: { color: 'rgba(255,255,255,0.03)' },
                    ticks: { color: '#6c6c7c', font: { size: 10 } }
                },
                y: {
                    grid: { color: 'rgba(255,255,255,0.03)' },
                    ticks: {
                        color: '#6c6c7c',
                        font: { size: 10 },
                        callback: (val) => '$' + val
                    },
                    beginAtZero: true
                }
            },
            animation: {
                duration: 1000,
                easing: 'easeOutCubic'
            }
        }
    });
}

function renderRecentTransactions(transactions) {
    const container = document.getElementById('recentTransactions');

    if (!transactions.length) {
        container.innerHTML = '<div class="empty-state">No expenses yet. Add your first one!</div>';
        return;
    }

    container.innerHTML = transactions.slice(0, 5).map(t => createTransactionHTML(t)).join('');
}

// ==================== BUDGET ====================
async function loadBudgets() {
    try {
        // fetch budgets and current month summary in parallel
        const [budgetRes, summaryRes] = await Promise.all([
            fetch(`${API_BASE}/budgets`),
            fetch(`${API_BASE}/dashboard/summary`)
        ]);

        if (!budgetRes.ok) throw new Error('Failed to load budgets');

        const budgetData = await budgetRes.json();
        const summary = summaryRes.ok ? await summaryRes.json() : { by_category: [] };

        // build spending map from summary
        const spendingMap = {};
        (summary.by_category || []).forEach(item => {
            spendingMap[item.category] = item.total;
        });

        budgets = budgetData.budgets || [];
        renderBudgets(budgets, spendingMap);
    } catch (err) {
        console.error('Budget load error:', err);
        document.getElementById('budgetList').innerHTML =
            '<div class="empty-state">Set your first budget below!</div>';
    }
}

// budget warning turns from green to yellow at 80%, red at 100% - simple but effective
function renderBudgets(budgetArray, spending) {
    const container = document.getElementById('budgetList');

    if (!budgetArray.length) {
        container.innerHTML = '<div class="empty-state">No budgets set yet. Add one below!</div>';
        return;
    }

    container.innerHTML = budgetArray.map(budget => {
        const cat = budget.category;
        // backend returns monthly_limit for each budget item
        const limit = budget.monthly_limit || 0;
        const spent = spending[cat] || 0;
        const percentage = limit > 0 ? Math.min((spent / limit) * 100, 100) : 0;
        const actualPercentage = limit > 0 ? (spent / limit) * 100 : 0;

        // Determine bar status color
        let barClass = 'safe';
        if (actualPercentage >= 100) barClass = 'over';
        else if (actualPercentage >= 80) barClass = 'danger';
        else if (actualPercentage >= 60) barClass = 'warning';

        const catInfo = CATEGORIES[cat] || CATEGORIES.other;

        return `
            <div class="budget-item">
                <div class="budget-header">
                    <span class="budget-category">
                        <span>${catInfo.icon}</span>
                        <span>${catInfo.label}</span>
                    </span>
                    <div style="display:flex;align-items:center;gap:8px">
                        <span class="budget-amounts">${formatCurrency(spent)} / ${formatCurrency(limit)}</span>
                        <button class="budget-delete" onclick="deleteBudget('${cat}')" title="Remove budget">🗑️</button>
                    </div>
                </div>
                <div class="budget-bar-container">
                    <div class="budget-bar ${barClass}" style="width: ${percentage}%"></div>
                </div>
            </div>
        `;
    }).join('');
}

async function saveBudget() {
    const category = document.getElementById('budgetCategory').value;
    const amount = parseFloat(document.getElementById('budgetAmount').value);

    if (!category || !amount) return;

    try {
        // backend expects { category, monthly_limit }
        const response = await fetch(`${API_BASE}/budgets`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ category, monthly_limit: amount })
        });

        if (!response.ok) throw new Error('Failed to save budget');

        document.getElementById('budgetForm').reset();
        showToast('Budget saved!');
        loadBudgets();
    } catch (err) {
        showToast('Failed to save budget. Try again.');
        console.error('Save budget error:', err);
    }
}

async function deleteBudget(category) {
    try {
        const response = await fetch(`${API_BASE}/budgets/${category}`, {
            method: 'DELETE'
        });

        if (!response.ok) throw new Error('Failed to delete budget');

        showToast('Budget removed');
        loadBudgets();
    } catch (err) {
        showToast('Failed to remove budget.');
        console.error('Delete budget error:', err);
    }
}

// ==================== HISTORY ====================
function initHistory() {
    const searchInput = document.getElementById('searchInput');
    const filterCategory = document.getElementById('filterCategory');
    const filterMonth = document.getElementById('filterMonth');
    const exportBtn = document.getElementById('exportBtn');

    // Set default month filter to current month
    const now = new Date();
    filterMonth.value = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;

    // Debounced search - don't hammer the filter on every keystroke
    let searchTimeout;
    searchInput.addEventListener('input', () => {
        clearTimeout(searchTimeout);
        searchTimeout = setTimeout(filterHistory, 300);
    });

    filterCategory.addEventListener('change', filterHistory);
    filterMonth.addEventListener('change', filterHistory);
    exportBtn.addEventListener('click', exportCSV);
}

async function loadHistory() {
    try {
        const response = await fetch(`${API_BASE}/expenses`);
        if (!response.ok) throw new Error('Failed to load expenses');
        const data = await response.json();
        // backend returns { expenses: [...], count: N }
        expenses = data.expenses || [];
        filterHistory();
    } catch (err) {
        console.error('History load error:', err);
        document.getElementById('historyList').innerHTML =
            '<div class="empty-state">Could not load expenses</div>';
    }
}

function filterHistory() {
    const search = document.getElementById('searchInput').value.toLowerCase();
    const category = document.getElementById('filterCategory').value;
    const month = document.getElementById('filterMonth').value;

    let filtered = [...expenses];

    // Filter by search text
    if (search) {
        filtered = filtered.filter(e =>
            (e.vendor && e.vendor.toLowerCase().includes(search)) ||
            (e.notes && e.notes.toLowerCase().includes(search)) ||
            (e.category && e.category.toLowerCase().includes(search))
        );
    }

    // Filter by category
    if (category) {
        filtered = filtered.filter(e => e.category === category);
    }

    // Filter by month (format YYYY-MM)
    if (month) {
        filtered = filtered.filter(e => e.date && e.date.startsWith(month));
    }

    renderHistoryList(filtered);
}

function renderHistoryList(items) {
    const container = document.getElementById('historyList');

    if (!items.length) {
        container.innerHTML = '<div class="empty-state">No expenses found</div>';
        return;
    }

    // Sort by date, newest first
    items.sort((a, b) => new Date(b.date) - new Date(a.date));

    container.innerHTML = items.map(t => createTransactionHTML(t, true)).join('');
}

// CSV export - uses the backend endpoint for a proper server-generated CSV
function exportCSV() {
    // build query params based on current filters
    const category = document.getElementById('filterCategory').value;
    const month = document.getElementById('filterMonth').value;

    let url = `${API_BASE}/export/csv?`;
    const params = [];

    if (month) {
        const [year, mon] = month.split('-');
        params.push(`year=${year}`);
        params.push(`month=${parseInt(mon)}`);
    }

    // note: backend csv endpoint doesn't support category filter directly,
    // but we'll use client-side export as fallback for filtered results
    if (category || document.getElementById('searchInput').value) {
        // use client-side CSV generation for filtered results
        exportCSVClientSide();
        return;
    }

    // trigger download from backend
    window.location.href = url + params.join('&');
    showToast('Downloading CSV...');
}

// fallback client-side CSV export for when filters are active
function exportCSVClientSide() {
    const search = document.getElementById('searchInput').value.toLowerCase();
    const category = document.getElementById('filterCategory').value;
    const month = document.getElementById('filterMonth').value;

    let filtered = [...expenses];
    if (search) filtered = filtered.filter(e => (e.vendor || '').toLowerCase().includes(search) || (e.notes || '').toLowerCase().includes(search));
    if (category) filtered = filtered.filter(e => e.category === category);
    if (month) filtered = filtered.filter(e => e.date && e.date.startsWith(month));

    if (!filtered.length) {
        showToast('No expenses to export');
        return;
    }

    // Build CSV content
    const headers = ['Date', 'Vendor', 'Category', 'Amount', 'Notes'];
    const rows = filtered.map(e => [
        e.date,
        `"${(e.vendor || '').replace(/"/g, '""')}"`,
        CATEGORIES[e.category]?.label || e.category,
        e.amount?.toFixed(2) || '0.00',
        `"${(e.notes || '').replace(/"/g, '""')}"`
    ]);

    const csv = [headers.join(','), ...rows.map(r => r.join(','))].join('\n');

    // Trigger download
    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `expenses-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    showToast(`Exported ${filtered.length} expenses`);
}

// Delete an expense
async function deleteExpense(id) {
    if (!confirm('Delete this expense?')) return;

    try {
        const response = await fetch(`${API_BASE}/expenses/${id}`, {
            method: 'DELETE'
        });

        if (!response.ok) throw new Error('Failed to delete');

        showToast('Expense deleted');
        loadHistory();
        loadDashboard();
    } catch (err) {
        showToast('Failed to delete expense');
        console.error('Delete error:', err);
    }
}

// ==================== HELPERS ====================

// Create a transaction list item - reused in dashboard and history
function createTransactionHTML(t, showDelete = false) {
    const catInfo = CATEGORIES[t.category] || CATEGORIES.other;
    const dateStr = formatDate(t.date);

    return `
        <div class="transaction-item">
            <div class="transaction-icon ${t.category || 'other'}">
                ${catInfo.icon}
            </div>
            <div class="transaction-details">
                <div class="transaction-vendor">${escapeHTML(t.vendor || 'Unknown')}</div>
                <div class="transaction-meta">${catInfo.label} · ${dateStr}</div>
            </div>
            <div class="transaction-amount">-${formatCurrency(t.amount || 0)}</div>
            ${showDelete ? `<button class="transaction-delete" onclick="deleteExpense(${t.id})" title="Delete">🗑️</button>` : ''}
        </div>
    `;
}

// Format currency nicely - always shows 2 decimal places
function formatCurrency(amount) {
    return new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'USD',
        minimumFractionDigits: 2
    }).format(amount);
}

// Format dates nicely - "Jan 15" style for compact display
function formatDate(dateStr) {
    if (!dateStr) return '';
    const date = new Date(dateStr + 'T00:00:00'); // avoid timezone issues
    return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

// Escape HTML to prevent XSS - important for user-supplied vendor names
function escapeHTML(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

// Toast notification - quick feedback for user actions
function showToast(message) {
    const toast = document.getElementById('toast');
    const toastMsg = document.getElementById('toastMessage');
    toastMsg.textContent = message;
    toast.hidden = false;

    // Force reflow for animation
    toast.offsetHeight;
    toast.classList.add('show');

    setTimeout(() => {
        toast.classList.remove('show');
        setTimeout(() => { toast.hidden = true; }, 300);
    }, 2500);
}
