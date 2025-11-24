const sampleData = {
    lastUpdated: "2025-10-07T22:00:00+07:00",
    metrics: {
        mae: 412.37,
        rmse: 512.42,
        mape: 2.31
    },
    history: [
        { date: "2025-09-28", close: 61234 },
        { date: "2025-09-29", close: 61590 },
        { date: "2025-09-30", close: 61812 },
        { date: "2025-10-01", close: 62310 },
        { date: "2025-10-02", close: 62840 },
        { date: "2025-10-03", close: 62975 },
        { date: "2025-10-04", close: 63100 }
    ],
    forecast: [
        { date: "2025-10-05", predictedClose: 63410 },
        { date: "2025-10-06", predictedClose: 63840 },
        { date: "2025-10-07", predictedClose: 64012 },
        { date: "2025-10-08", predictedClose: 64290 },
        { date: "2025-10-09", predictedClose: 64670 },
        { date: "2025-10-10", predictedClose: 64935 },
        { date: "2025-10-11", predictedClose: 65280 },
        { date: "2025-10-12", predictedClose: 65510 },
        { date: "2025-10-13", predictedClose: 65745 },
        { date: "2025-10-14", predictedClose: 66020 },
        { date: "2025-10-15", predictedClose: 66310 },
        { date: "2025-10-16", predictedClose: 66575 },
        { date: "2025-10-17", predictedClose: 66820 },
        { date: "2025-10-18", predictedClose: 67055 }
    ],
    forecastHistory: [
        { date: "2025-10-05", close: 63410, open: 63100, high: 64000, low: 62800, volume: 4.00e10 },
        { date: "2025-10-06", close: 63840, open: 63410, high: 64200, low: 63200, volume: 3.95e10 },
        { date: "2025-10-07", close: 64012, open: 63840, high: 64500, low: 63500, volume: 3.98e10 },
        { date: "2025-10-08", close: 64290, open: 64012, high: 64800, low: 63800, volume: 4.02e10 },
        { date: "2025-10-09", close: 64670, open: 64290, high: 65100, low: 64000, volume: 4.06e10 },
        { date: "2025-10-10", close: 64935, open: 64670, high: 65300, low: 64300, volume: 4.10e10 },
        { date: "2025-10-11", close: 65280, open: 64935, high: 65600, low: 64600, volume: 4.12e10 },
        { date: "2025-10-12", close: 65510, open: 65280, high: 65850, low: 64850, volume: 4.14e10 },
        { date: "2025-10-13", close: 65745, open: 65510, high: 66100, low: 65020, volume: 4.16e10 },
        { date: "2025-10-14", close: 66020, open: 65745, high: 66400, low: 65310, volume: 4.18e10 },
        { date: "2025-10-15", close: 66310, open: 66020, high: 66680, low: 65550, volume: 4.20e10 },
        { date: "2025-10-16", close: 66575, open: 66310, high: 66950, low: 65820, volume: 4.23e10 },
        { date: "2025-10-17", close: 66820, open: 66575, high: 67200, low: 66070, volume: 4.25e10 },
        { date: "2025-10-18", close: 67055, open: 66820, high: 67450, low: 66290, volume: 4.27e10 }
    ]
};

const CURRENCY_CONFIG = {
    USD: { label: "USD", locale: "en-US", rate: 1, fractionDigits: 2 },
    IDR: { label: "IDR", locale: "id-ID", rate: 15500, fractionDigits: 0 },
    GBP: { label: "GBP", locale: "en-GB", rate: 0.78, fractionDigits: 2 }
};

const FORECAST_HORIZON_DAYS = 7;

let currentCurrency = "USD";
let priceChart;
let dashboardData = null;

function getCurrencyConfig(currency = currentCurrency) {
    return CURRENCY_CONFIG[currency] || CURRENCY_CONFIG.USD;
}

function convertCurrency(valueUSD, currency = currentCurrency) {
    if (!Number.isFinite(valueUSD)) {
        return NaN;
    }
    const config = getCurrencyConfig(currency);
    return valueUSD * config.rate;
}

function formatConvertedCurrency(convertedValue, currency = currentCurrency) {
    if (!Number.isFinite(convertedValue)) {
        return "-";
    }
    const config = getCurrencyConfig(currency);
    return new Intl.NumberFormat(config.locale, {
        style: "currency",
        currency: config.label,
        maximumFractionDigits: config.fractionDigits ?? 2
    }).format(convertedValue);
}

function getForecastData() {
    if (!dashboardData || !Array.isArray(dashboardData.forecast)) {
        return [];
    }
    return dashboardData.forecast;
}

function formatHorizonLabel() {
    const days = FORECAST_HORIZON_DAYS;
    if (days === 7) {
        return "7 Hari";
    }
    if (days === 14) {
        return "14 Hari";
    }
    if (days % 30 === 0) {
        const months = Math.round(days / 30);
        return months === 1 ? "1 Bulan" : `${months} Bulan`;
    }
    return `${days} Hari`;
}

async function loadPredictionData() {
    if (window.predictionPayload) {
        return normalizePayload(window.predictionPayload);
    }

    try {
        const response = await fetch("predictions.json", { cache: "no-store" });
        if (!response.ok) {
            throw new Error("predictions.json not found");
        }
        const payload = await response.json();
        return normalizePayload(payload);
    } catch (error) {
        console.info("Menggunakan sampleData karena data eksternal belum tersedia.", error.message);
        return normalizePayload(sampleData);
    }
}

function normalizePayload(payload) {
    const metrics = payload.metrics || {};
    const history = Array.isArray(payload.history) ? payload.history : [];
    const rawForecastHistory = Array.isArray(payload.forecastHistory)
    ? payload.forecastHistory
    : [];
    const normalizedForecastHistory = rawForecastHistory
    .map(item => ({
        date: item.date || item.Date || null,
        close: Number(
            item.close ?? item.Close ?? item.predictedClose ?? item.predicted_close
        )
    })).filter(entry => entry.date && Number.isFinite(entry.close));

    const explicitForecast = Array.isArray(payload.forecast) ? payload.forecast : null;
    let forecastArray = explicitForecast;

    if (!forecastArray) {
        const forecastsObj = (payload.forecasts && typeof payload.forecasts === "object") ? payload.forecasts : {};
        const defaultKey = payload.defaultForecastKey
            ? String(payload.defaultForecastKey)
            : (Array.isArray(payload.forecastHorizonDays) && payload.forecastHorizonDays.length
                ? String(payload.forecastHorizonDays[0])
                : String(FORECAST_HORIZON_DAYS));

        const candidate = forecastsObj[defaultKey] || forecastsObj[String(FORECAST_HORIZON_DAYS)];
        if (Array.isArray(candidate)) {
            forecastArray = candidate;
        } else {
            const firstArray = Object.values(forecastsObj).find(items => Array.isArray(items));
            if (firstArray) {
                forecastArray = firstArray;
            }
        }
    }

    forecastArray = Array.isArray(forecastArray) ? forecastArray : [];

    return {
        lastUpdated: payload.lastUpdated || null,
        metrics: {
            mae: Number.isFinite(metrics.mae) ? Number(metrics.mae) : null,
            rmse: Number.isFinite(metrics.rmse) ? Number(metrics.rmse) : null,
            mape: Number.isFinite(metrics.mape) ? Number(metrics.mape) : null
        },
        history: history.map(item => ({
            date: item.date || item.Date || null,
            close: Number(item.close ?? item.Close)
        })).filter(entry => entry.date && Number.isFinite(entry.close)),
        forecast: forecastArray.map(item => ({
            date: item.date || item.Date || null,
            predictedClose: Number(
                item.predictedClose ?? item.predicted_close ?? item.Close
            )
        })).filter(entry => entry.date && Number.isFinite(entry.predictedClose)),
        forecastHistory: normalizedForecastHistory
    };
}

function formatCurrency(valueUSD, currency = currentCurrency) {
    const converted = convertCurrency(valueUSD, currency);
    return formatConvertedCurrency(converted, currency);
}

function formatPercentage(value) {
    if (typeof value !== "number" || Number.isNaN(value)) {
        return "–";
    }
    return `${value.toFixed(2)}%`;
}

function formatDate(value) {
    if (!value) {
        return "–";
    }
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
        return value;
    }
    return date.toLocaleDateString("id-ID", {
        year: "numeric",
        month: "short",
        day: "numeric"
    });
}

function formatError(valueUSD) {
    if (typeof valueUSD !== "number" || Number.isNaN(valueUSD)) {
        return '-';
    }
    const converted = convertCurrency(valueUSD, currentCurrency);
    const config = getCurrencyConfig(currentCurrency);
    return new Intl.NumberFormat(config.locale, {
        maximumFractionDigits: config.fractionDigits ?? 2
    }).format(converted);
}

function createCSV(headers, rows) {
    const escape = value => {
        if (value === null || value === undefined) {
            return '';
        }
        const str = String(value);
        if (/[",]/.test(str)) {
            return `"${str.replace(/"/g, '""')}"`;
        }
        return str;
    };

    const headerLine = headers.map(header => escape(header.label)).join(',');
    const dataLines = rows.map(row => headers.map(header => {
        const cell = typeof header.value === 'function' ? header.value(row) : row[header.value];
        return escape(cell);
    }).join(','));
    return [headerLine, ...dataLines].join('\r\n');
}

function downloadCSV(filename, content) {
    const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.style.display = 'none';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
}

function setupDownloadButtons() {
    const rawBtn = document.getElementById('download-raw');
    const forecastBtn = document.getElementById('download-forecast');
    const combinedBtn = document.getElementById('download-combined');

    if (rawBtn) {
        rawBtn.addEventListener('click', () => {
            const link = document.createElement('a');
            link.href = '../Bitcoin.csv';
            link.download = 'Bitcoin.csv';
            link.style.display = 'none';
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
        });
    }

    if (forecastBtn) {
        forecastBtn.addEventListener('click', () => {
            const forecastRows = getForecastData();
            if (!forecastRows.length) {
                alert('Data prediksi belum tersedia.');
                return;
            }
            const config = getCurrencyConfig(currentCurrency);
            const suffix = currentCurrency.toLowerCase();
            const headers = [
                { label: 'date', value: row => row.date },
                {
                    label: `predicted_close_${suffix}`,
                    value: row => {
                        const converted = convertCurrency(row.predictedClose, currentCurrency);
                        return Number.isFinite(converted)
                            ? converted.toFixed(config.fractionDigits ?? 2)
                            : '';
                    }
                }
            ];
            const csv = createCSV(headers, forecastRows);
            downloadCSV(`prediksi_${FORECAST_HORIZON_DAYS}_hari_${suffix}.csv`, csv);
        });
    }

    if (combinedBtn) {
        combinedBtn.addEventListener('click', () => {
            if (!dashboardData || !dashboardData.history) {
                alert('Data belum tersedia.');
                return;
            }
            const forecastRows = getForecastData();
            if (!dashboardData.history.length && !forecastRows.length) {
                alert('Data belum tersedia.');
                return;
            }
            const config = getCurrencyConfig(currentCurrency);
            const suffix = currentCurrency.toLowerCase();
            const combined = [
                ...dashboardData.history.map(item => ({
                    date: item.date,
                    actualClose: (() => {
                        const converted = convertCurrency(item.close, currentCurrency);
                        return Number.isFinite(converted)
                            ? converted.toFixed(config.fractionDigits ?? 2)
                            : '';
                    })(),
                    predictedClose: ''
                })),
                ...forecastRows.map(item => ({
                    date: item.date,
                    actualClose: '',
                    predictedClose: (() => {
                        const converted = convertCurrency(item.predictedClose, currentCurrency);
                        return Number.isFinite(converted)
                            ? converted.toFixed(config.fractionDigits ?? 2)
                            : '';
                    })()
                }))
            ];
            const headers = [
                { label: 'date', value: row => row.date },
                { label: `actual_close_${suffix}`, value: row => row.actualClose },
                { label: `predicted_close_${suffix}`, value: row => row.predictedClose }
            ];
            const csv = createCSV(headers, combined);
            downloadCSV(`aktual_dan_prediksi_${FORECAST_HORIZON_DAYS}_hari_${suffix}.csv`, csv);
        });
    }
}

function renderMetrics(metrics, lastUpdated) {
    const maeEl = document.getElementById("metric-mae");
    const rmseEl = document.getElementById("metric-rmse");
    const mapeEl = document.getElementById("metric-mape");
    const updatedEl = document.getElementById("metric-updated");
    const footerYear = document.getElementById("footer-year");

    maeEl.textContent = formatError(metrics.mae);
    rmseEl.textContent = formatError(metrics.rmse);
    mapeEl.textContent = formatPercentage(metrics.mape);
    updatedEl.textContent = lastUpdated ? formatDate(lastUpdated) : "–";
    footerYear.textContent = new Date().getFullYear();
}

function renderTable(history, forecast) {
    const tableBody = document.getElementById("forecast-table");
    tableBody.innerHTML = "";

    const priceHeader = document.getElementById("forecast-price-header");
    if (priceHeader) {
        const config = getCurrencyConfig(currentCurrency);
        priceHeader.textContent = `Harga Prediksi (${config.label})`;
    }
    const sectionTitle = document.getElementById("forecast-section-title");
    if (sectionTitle) {
        sectionTitle.textContent = `Prediksi Harga Penutupan ${formatHorizonLabel()} Ke Depan`;
    }

    if (!forecast.length) {
        tableBody.innerHTML = '<tr><td colspan="3">Data prediksi belum tersedia.</td></tr>';
        return;
    }

    const lastActual = history.at(-1);
    let previousPrice = lastActual ? lastActual.close : null;

    forecast.forEach(entry => {
        const row = document.createElement("tr");
        const priceUSD = entry.predictedClose;
        let change = null;

        if (Number.isFinite(previousPrice)) {
            change = ((priceUSD - previousPrice) / previousPrice) * 100;
        }

        const dateCell = document.createElement("td");
        dateCell.textContent = formatDate(entry.date);

        const priceCell = document.createElement("td");
        priceCell.textContent = formatCurrency(priceUSD);

        const changeCell = document.createElement("td");
        changeCell.classList.add("change-cell");
        if (Number.isFinite(change)) {
            if (change > 0) {
                changeCell.classList.add("change-positive");
            } else if (change < 0) {
                changeCell.classList.add("change-negative");
            } else {
                changeCell.classList.add("change-neutral");
            }
            changeCell.textContent = `${change.toFixed(2)}%`;
        } else {
            changeCell.classList.add("change-neutral");
            changeCell.textContent = "–";
        }

        row.append(dateCell, priceCell, changeCell);
        tableBody.appendChild(row);
        previousPrice = priceUSD;
    });
}

function renderChart(history, forecast, showForecast) {
    const ctx = document.getElementById("price-chart");
    const currencyConfig = getCurrencyConfig(currentCurrency);
    const currencyFormatter = new Intl.NumberFormat(currencyConfig.locale, {
        style: "currency",
        currency: currencyConfig.label,
        maximumFractionDigits: currencyConfig.fractionDigits ?? 2
    });

    const historyLabels = history.map(item => item.date);
    const historyDataConverted = history.map(item => convertCurrency(item.close, currentCurrency));
    const forecastLabels = forecast.map(item => item.date);
    const forecastDataConverted = forecast.map(item => convertCurrency(item.predictedClose, currentCurrency));

    const labels = [...historyLabels, ...forecastLabels];
    const datasets = [
        {
            label: "Harga Aktual",
            data: [...historyDataConverted, ...Array(forecastDataConverted.length).fill(null)],
            borderColor: "#2563eb",
            backgroundColor: "rgba(37, 99, 235, 0.1)",
            borderWidth: 3,
            tension: 0.25,
            pointRadius: 0
        },
        {
            label: `Harga Prediksi (${formatHorizonLabel()} Ke Depan)`,
            data: [...Array(historyDataConverted.length).fill(null), ...forecastDataConverted],
            borderColor: "#f97316",
            backgroundColor: "rgba(249, 115, 22, 0.1)",
            borderWidth: 3,
            tension: 0.25,
            pointRadius: 0,
            pointHoverRadius: 4,
            hidden: !showForecast
        }
    ];

    if (priceChart) {
        priceChart.data.labels = labels;
        priceChart.data.datasets = datasets;
        priceChart.options.scales.y.ticks.callback = value => currencyFormatter.format(value);
        priceChart.options.plugins.tooltip.callbacks.label = context => {
            const label = context.dataset.label || "";
            const formattedValue = currencyFormatter.format(context.parsed.y);
            return `${label}: ${formattedValue}`;
        };
        priceChart.update();
        return;
    }

    priceChart = new Chart(ctx, {
        type: "line",
        data: {
            labels,
            datasets
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: {
                    ticks: {
                        maxTicksLimit: 10,
                        callback: value => formatDate(labels[value])
                    },
                    grid: { display: false }
                },
                y: {
                    ticks: {
                        callback: value => currencyFormatter.format(value)
                    }
                }
            },
            interaction: {
                intersect: false,
                mode: "index"
            },
            plugins: {
                legend: {
                    display: true
                },
                tooltip: {
                    callbacks: {
                        label(context) {
                            const label = context.dataset.label || "";
                            const formattedValue = currencyFormatter.format(context.parsed.y);
                            return `${label}: ${formattedValue}`;
                        }
                    }
                }
            }
        }
    });
}

async function initDashboard() {
    const toggleForecast = document.getElementById("toggle-forecast");
    const currencySelector = document.getElementById("currency-selector");
    dashboardData = await loadPredictionData();

    renderMetrics(dashboardData.metrics, dashboardData.lastUpdated);
    renderTable(dashboardData.history, getForecastData());
    renderChart(dashboardData.history, getForecastData(), toggleForecast ? toggleForecast.checked : true);
    setupDownloadButtons();

    if (currencySelector) {
        currencySelector.value = currentCurrency;
        currencySelector.addEventListener("change", event => {
            const selected = event.target.value;
            currentCurrency = CURRENCY_CONFIG[selected] ? selected : "USD";
            renderMetrics(dashboardData.metrics, dashboardData.lastUpdated);
            renderTable(dashboardData.history, getForecastData());
            renderChart(
                dashboardData.history,
                getForecastData(),
                toggleForecast ? toggleForecast.checked : true
            );
        });
    }

    if (toggleForecast) {
        toggleForecast.addEventListener("change", () => {
            if (dashboardData) {
                renderChart(dashboardData.history, getForecastData(), toggleForecast.checked);
            }
        });
    }
}

document.addEventListener("DOMContentLoaded", initDashboard);
