import numpy as np
import pandas as pd
import json
from pathlib import Path
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from tensorflow.keras.losses import Huber
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import GRU, Dense
from tensorflow.keras.optimizers import Adam
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
from sklearn.metrics import mean_absolute_error, mean_squared_error, mean_absolute_percentage_error


# konfigurasi: prediksi harga absolut (melalui log-price untuk stabilitas)
PREDICT_LOG_RETURN = False

BASE_DATA_PATH = Path('Bitcoin.csv')
COMBINED_INPUT_PATH = Path('web/data_input_with_predictions.csv')
PREDICTION_PATH = Path('web/predictions.json')


def load_input_data() -> pd.DataFrame:
    # candidate_paths = [COMBINED_INPUT_PATH, BASE_DATA_PATH]
    candidate_paths = [BASE_DATA_PATH]

    for source_path in candidate_paths:
        if not source_path.exists():
            continue
        try:
            df = pd.read_csv(source_path, parse_dates=['Date'])
        except pd.errors.EmptyDataError:
            print(f"Peringatan: {source_path.resolve()} kosong. Melewati berkas ini.")
            continue
        except Exception as exc:
            print(f"Peringatan: Gagal membaca {source_path.resolve()} ({exc}). Melewati berkas ini.")
            continue

        if df.empty or 'Date' not in df.columns:
            print(f"Peringatan: {source_path.resolve()} tidak memiliki data valid. Melewati berkas ini.")
            continue

        print(f"Membaca data input dari: {source_path.resolve()}")
        df = df[['Date', 'Close', 'High', 'Low', 'Open', 'Volume']].copy()
        df.sort_values('Date', inplace=True)
        df = df.drop_duplicates(subset='Date', keep='last').reset_index(drop=True)
        return df

    raise FileNotFoundError(
        "Tidak ditemukan data input yang valid. Pastikan 'Bitcoin.csv' tersedia atau "
        "'web/data_input_with_predictions.csv' berisi data yang benar."
    )

# menampilkan dataset
dataset = load_input_data()
print(dataset)


# menampilkan informasi tentang dataset
print(dataset.info())
print(dataset.describe())
print(dataset.dtypes)


# mengubah kolom date menjadi datetime dan memastikan tipe numerik
dataset['Date'] = pd.to_datetime(dataset['Date'], format='%Y-%m-%d', errors='coerce')
dataset.sort_values('Date', inplace=True)
dataset = dataset[['Date', 'Close', 'High', 'Low', 'Open', 'Volume']].copy()
for col in ['High', 'Low', 'Open', 'Close', 'Volume']:
    dataset[col] = dataset[col].astype(float)

def add_directional_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out['Return'] = out['Close'].pct_change()
    out['LogReturn'] = np.log1p(out['Return'])

    for w in (7, 14, 30, 90):
        sma = out['Close'].rolling(window=w, min_periods=1).mean()
        out[f'SMA_{w}'] = sma
        out[f'SMA_{w}_diff'] = np.where(sma != 0, (out['Close'] / sma) - 1.0, 0.0)

    out['Volatility_7'] = out['Return'].rolling(window=7, min_periods=1).std()
    roll_mean_90 = out['Close'].rolling(window=90, min_periods=1).mean()
    roll_std_90 = out['Close'].rolling(window=90, min_periods=1).std().replace(0.0, np.nan)
    out['ZScore_90'] = (out['Close'] - roll_mean_90) / roll_std_90

    out = out.replace([np.inf, -np.inf], np.nan)
    out.bfill(inplace=True)
    out.ffill(inplace=True)
    return out


def append_previous_forecasts(dataset: pd.DataFrame, prediction_path: Path = Path('web/predictions.json')) -> pd.DataFrame:
    """Append stored forecast rows (if any) as synthetic history for future training runs."""
    predictions_path = PREDICTION_PATH
    if not predictions_path.exists() or dataset.empty:
        return dataset

    try:
        payload = json.loads(predictions_path.read_text(encoding='utf-8'))
    except Exception as exc:
        print(f"Gagal membaca {predictions_path}: {exc}")
        return dataset

    forecast_entries = payload.get('forecastHistory') or payload.get('forecast')
    if not isinstance(forecast_entries, list) or not forecast_entries:
        return dataset

    last_actual_date = dataset['Date'].max()
    baseline_volume = dataset['Volume'].tail(30).mean()
    if not np.isfinite(baseline_volume):
        baseline_volume = float(dataset['Volume'].iloc[-1])

    prev_row = dataset.iloc[-1]
    prev_close = float(prev_row['Close'])
    prev_high = float(prev_row['High'])
    prev_low = float(prev_row['Low'])
    prev_volume = float(prev_row['Volume'])

    appended_rows = []
    for entry in forecast_entries:
        date_val = pd.to_datetime(entry.get('date'), errors='coerce')
        if pd.isna(date_val) or date_val <= last_actual_date:
            continue

        close_key = 'close' if 'close' in entry else 'predictedClose'
        predicted_close = entry.get(close_key)
        if predicted_close is None:
            continue

        close_val = float(predicted_close)
        if not np.isfinite(close_val):
            continue

        if 'open' in entry and 'high' in entry and 'low' in entry and 'volume' in entry:
            open_val = float(entry.get('open', prev_close))
            high_val = float(entry.get('high', close_val))
            low_val = float(entry.get('low', close_val))
            volume_val = float(entry.get('volume', baseline_volume))
        else:
            open_val = prev_close
            high_ratio = prev_high / prev_close if prev_close else 1.0
            if not np.isfinite(high_ratio) or high_ratio < 1.0:
                high_ratio = 1.01
            high_val = close_val * high_ratio

            low_ratio = prev_low / prev_close if prev_close else 1.0
            if not np.isfinite(low_ratio) or low_ratio <= 0 or low_ratio > 1.0:
                low_ratio = 0.99
            low_val = close_val * low_ratio
            low_val = min(low_val, close_val)
            high_val = max(high_val, close_val)

            if np.isfinite(prev_volume) and np.isfinite(baseline_volume):
                volume_val = 0.5 * prev_volume + 0.5 * baseline_volume
            else:
                volume_val = prev_volume if np.isfinite(prev_volume) else baseline_volume

        appended_rows.append({
            'Date': date_val,
            'Close': close_val,
            'High': high_val,
            'Low': low_val,
            'Open': open_val,
            'Volume': volume_val
        })

        prev_close, prev_high, prev_low, prev_volume = close_val, high_val, low_val, volume_val
        last_actual_date = date_val

    if not appended_rows:
        return dataset

    forecast_df = pd.DataFrame(appended_rows)
    merged = pd.concat([dataset, forecast_df], ignore_index=True)
    merged.sort_values('Date', inplace=True)
    merged = merged.drop_duplicates(subset='Date', keep='last').reset_index(drop=True)
    print(f"Menambahkan {len(appended_rows)} baris prediksi sebelumnya ke dataset.")
    return merged


dataset['DateOrdinal'] = dataset['Date'].map(pd.Timestamp.toordinal).astype('int64')

raw_history = dataset.copy()
dataset = add_directional_features(dataset)

avg_high_spread = ((dataset['High'] - dataset['Close']) / dataset['Close']).clip(lower=0).tail(60).mean()
avg_low_spread = ((dataset['Close'] - dataset['Low']) / dataset['Close']).clip(lower=0).tail(60).mean()
avg_volume_recent = dataset['Volume'].tail(60).mean()

print(dataset)
print(dataset.dtypes)


# memisahkan fitur dan label
feature_columns = [
    'High','Low','Open','Volume','DateOrdinal',
    'Return','LogReturn',
    'SMA_7','SMA_14','SMA_30','SMA_90',
    'SMA_7_diff','SMA_14_diff','SMA_30_diff','SMA_90_diff',
    'Volatility_7','ZScore_90'
]
x = dataset[feature_columns].copy()

if PREDICT_LOG_RETURN:
    # log-return tidak tersedia setelah penyederhanaan fitur
    raise ValueError("PREDICT_LOG_RETURN=True tidak didukung dalam konfigurasi fitur ini")
else:
    y = np.log(dataset['Close'].astype(float)).copy()

print(x)
print(y)


# membuat data training & testing
x_train, x_test, y_train, y_test = train_test_split(x, y, test_size=0.2, shuffle=False)

print(x_train)
print(x_test)


# normalisasi data
scaler_X = StandardScaler()
scaler_y = StandardScaler()

x_train_scaled = pd.DataFrame(
    scaler_X.fit_transform(x_train[feature_columns]),
    columns=feature_columns,
    index=x_train.index
)
x_test_scaled = pd.DataFrame(
    scaler_X.transform(x_test[feature_columns]),
    columns=feature_columns,
    index=x_test.index
)

print("scaled shapes: ", x_train_scaled.shape, x_test_scaled.shape)
print(x_train_scaled.dtypes)


# membuat data time series (windowing)
def make_sliding_windows(x, y, window=60, horizon=1, stride=1):
    xv = x.values if isinstance(x, (pd.DataFrame, pd.Series)) else x
    yv = y.values if isinstance(y, (pd.DataFrame, pd.Series)) else y
    n = len(xv)
    if n < window + horizon:
        raise ValueError('Data terlalu pendek untuk window + horizon')

    out_x, out_y, out_idx = [], [], []

    for i in range(window, n - horizon + 1, stride):
        out_x.append(xv[i-window:i])
        future_slice = yv[i:i + horizon]
        out_y.append(future_slice)
        if hasattr(x, "index"):
            out_idx.append(x.index[i + horizon - 1])

    x_seq = np.asarray(out_x, dtype=np.float32)
    y_seq = np.asarray(out_y, dtype=np.float32)
    idx = pd.Index(out_idx, name=(getattr(getattr(x, "index", None), "name", None) or "target_time")) if out_idx else None
    return x_seq, y_seq, idx

W, H, S = 90, 1, 1
xtr_seq, ytr_seq, idx_tr = make_sliding_windows(x_train_scaled, y_train, window=W, horizon=H, stride=S)
xte_seq, yte_seq, idx_te = make_sliding_windows(x_test_scaled, y_test, window=W, horizon=H, stride=S)

ytr_sc = scaler_y.fit_transform(ytr_seq)
yte_sc = scaler_y.transform(yte_seq)

print('train windows:', xtr_seq.shape, '| Test windows:', xte_seq.shape)
print('target date range (train):', idx_tr.min(), '->', idx_tr.max())

print(x_train_scaled.dtypes)
assert not x_train_scaled.isna().any().any()


# bangun model GRU
W = xtr_seq.shape[1]
F = xtr_seq.shape[2]

xtr_seq = xtr_seq.astype('float32')
xte_seq = xte_seq.astype('float32')
ytr_sc = ytr_sc.astype('float32')
yte_sc = yte_sc.astype('float32')

model = Sequential()
model.add(GRU(128, return_sequences=True, input_shape=(W, xtr_seq.shape[2]), dropout=0.2))
model.add(GRU(64, dropout=0.2))
model.add(Dense(64, activation='relu'))
model.add(Dense(H))
model.compile(optimizer=Adam(2e-4), loss=Huber(delta=1.0), metrics=['mse','mape','mae'])
model.summary()

es = EarlyStopping(monitor='val_loss', patience=15, restore_best_weights=True)
rlr = ReduceLROnPlateau(monitor='val_loss', factor=0.5, patience=5, 
                        min_lr=1e-5, verbose=1)


# training model
history = model.fit(xtr_seq, ytr_sc, validation_split = 0.15, 
                    epochs=250, batch_size=32, callbacks=[es, rlr],verbose=1)


def apply_outlier_guard(prices, baseline, max_daily_change=0.5):
    """Clamp predicted price path to avoid implausible jumps."""
    if max_daily_change is None:
        return np.asarray(prices, dtype=float)
    guarded = []
    prev = baseline if np.isfinite(baseline) else None
    for price in prices:
        candidate = float(price) if np.isfinite(price) else (prev if prev is not None else baseline)
        reference = prev if prev is not None else baseline
        if np.isfinite(reference):
            upper = reference * (1 + max_daily_change)
            lower = reference * (1 - max_daily_change)
            candidate = min(max(candidate, lower), upper)
        guarded.append(candidate)
        prev = candidate
    return np.asarray(guarded, dtype=float)


def forecast_next_days_batch(model, scaler_X, scaler_y, raw_history, feature_columns, window_size,
                             horizon=7, price_scale=1.0, price_bias=0.0, max_daily_change=0.5,
                             high_spread=0.0, low_spread=0.0, avg_volume=None):
    """Forecast the next horizon days, rolling forward in chunks of the model output."""
    if len(raw_history) < window_size:
        raise ValueError('Dataset terlalu pendek untuk window_size yang diberikan')

    raw_extended = raw_history[['Date', 'Close', 'High', 'Low', 'Open', 'Volume', 'DateOrdinal']].copy()
    future_records = []
    total_generated = 0
    current_date = raw_extended['Date'].iloc[-1]

    while total_generated < horizon:
        features_ext = add_directional_features(raw_extended)
        scaled_features_ext = pd.DataFrame(
            scaler_X.transform(features_ext[feature_columns]),
            columns=feature_columns,
            index=features_ext.index
        )
        window = scaled_features_ext.tail(window_size).values.reshape(1, window_size, len(feature_columns))

        y_pred_sc = model.predict(window, verbose=0)[0]
        y_pred_log = scaler_y.inverse_transform(y_pred_sc.reshape(1, -1))[0]
        close_pred_seq = price_scale * np.exp(y_pred_log) + price_bias

        baseline = float(raw_extended['Close'].iloc[-1])
        guarded_seq = apply_outlier_guard(close_pred_seq, baseline=baseline, max_daily_change=None)
        adjustments = np.sum(~np.isclose(close_pred_seq, guarded_seq, atol=1e-6, rtol=0))
        if adjustments:
            print(
                f"Outlier guard applied to {adjustments} dari {len(guarded_seq)} langkah "
                f"(batas +/-{max_daily_change * 100:.1f}%)."
            )

        for close_pred in guarded_seq:
            current_date = current_date + pd.Timedelta(days=1)

            last_row = raw_extended.iloc[-1]
            open_val = last_row['Close']
            high_val = close_pred * (1.0 + max(high_spread, 0.0))
            low_val = close_pred * (1.0 - max(low_spread, 0.0))
            base_volume = avg_volume if avg_volume is not None else raw_extended['Volume'].tail(30).mean()
            prev_volume = last_row['Volume'] if pd.notnull(last_row['Volume']) else base_volume
            volume_val = 0.5 * prev_volume + 0.5 * base_volume

            future_records.append({
                'Date': current_date,
                'PredictedClose': close_pred,
                'Open': open_val,
                'High': high_val,
                'Low': low_val,
                'Volume': volume_val
            })

            total_generated += 1

            new_row = pd.DataFrame([{
                'Date': current_date,
                'Close': close_pred,
                'High': high_val,
                'Low': low_val,
                'Open': open_val,
                'Volume': volume_val,
                'DateOrdinal': current_date.toordinal()
            }])

            raw_extended = pd.concat([raw_extended, new_row], ignore_index=True)

            if total_generated >= horizon:
                break

    return pd.DataFrame(future_records)


# evaluasi model menggunakan MAPE MAE RMSE

y_pred_sc = model.predict(xte_seq, verbose=0)
y_pred_inv = scaler_y.inverse_transform(y_pred_sc)
y_true_inv = scaler_y.inverse_transform(yte_sc)

# target adalah log-price

y_pred_price_base = np.exp(y_pred_inv)
y_true_price = np.exp(y_true_inv)

y_pred_base_flat = y_pred_price_base.reshape(-1)
y_true_flat = y_true_price.reshape(-1)
finite_mask = np.isfinite(y_pred_base_flat) & np.isfinite(y_true_flat)
y_pred_base_finite = y_pred_base_flat[finite_mask]
y_true_finite = y_true_flat[finite_mask]

# price_scale, price_bias = 1.0, 0.0
cal_len = min(30, y_true_finite.size)
if cal_len >= 2:
    cal_pred = y_pred_base_finite[-cal_len:]
    cal_true = y_true_finite[-cal_len:]
    cal_matrix = np.vstack([cal_pred, np.ones_like(cal_pred)]).T
    coeffs, *_ = np.linalg.lstsq(cal_matrix, cal_true, rcond=None)
    price_scale, price_bias = coeffs

y_pred_price = price_scale * y_pred_price_base + price_bias
y_pred_price_flat = y_pred_price.reshape(-1)[finite_mask]

mae = mean_absolute_error(y_true_finite, y_pred_price_flat)
mse = mean_squared_error(y_true_finite, y_pred_price_flat)
rmse = np.sqrt(mse)
mape = mean_absolute_percentage_error(y_true_finite, y_pred_price_flat) * 100

print(f"MAE: {mae:.2f}")
print(f"RMSE: {rmse:.2f}")
print(f"MAPE: {mape:.2f}%")

forecast_horizon = 7
future_forecast = forecast_next_days_batch(
    model=model,
    scaler_X=scaler_X,
    scaler_y=scaler_y,
    raw_history=dataset,
    feature_columns=feature_columns,
    window_size=W,
    horizon=forecast_horizon,
    price_scale=price_scale,
    price_bias=price_bias,
    max_daily_change=0.5,
    high_spread=avg_high_spread,
    low_spread=avg_low_spread,
    avg_volume=avg_volume_recent
)

future_forecast["Date"] = pd.to_datetime(future_forecast["Date"])

print(f"\nPrediksi harga penutupan {forecast_horizon} hari ke depan:")
print(future_forecast.head())

# visualisasi: 30 hari aktual terakhir + horizon default prediksi ke depan

history_df = dataset[['Date', 'Close']].copy()
history_tail = history_df.copy()

output_dir = Path('web')
output_dir.mkdir(parents=True, exist_ok=True)

history_records = raw_history.assign(
    date=raw_history['Date'].dt.strftime('%Y-%m-%d'),
    close=raw_history['Close'].astype(float),
    high = raw_history['High'].astype(float),
    low = raw_history['Low'].astype(float),
    open = raw_history['Open'].astype(float),
    volume = raw_history['Volume'].astype(float)
)[['Date', 'Close','High','Low','Open',"Volume"]].to_dict('records')

prediction_payload = {
    'lastUpdated': pd.Timestamp.utcnow().isoformat(),
    'metrics': {
        'mae': float(mae),
        'rmse': float(rmse),
        'mape': float(mape)
    },
    'history': history_records,
    'forecast': future_forecast.assign(
        date=future_forecast['Date'].dt.strftime('%Y-%m-%d'),
        predictedClose=future_forecast['PredictedClose'].astype(float)
    )[['date', 'predictedClose']].to_dict('records'),
    'forecastHistory': future_forecast.assign(
        date=future_forecast['Date'].dt.strftime('%Y-%m-%d'),
        close=future_forecast['PredictedClose'].astype(float),
        high=future_forecast['High'].astype(float),
        low=future_forecast['Low'].astype(float),
        open=future_forecast['Open'].astype(float),
        volume=future_forecast['Volume'].astype(float)
    )[['date', 'close', 'high', 'low', 'open', 'volume']].to_dict('records'),
    'forecastHorizonDays': [forecast_horizon],
    'defaultForecastKey': str(forecast_horizon)
}

with PREDICTION_PATH.open('w', encoding='utf-8') as f:
    json.dump(prediction_payload, f, indent=2, default=str)

print(f"Prediksi disimpan ke {PREDICTION_PATH.resolve()}")

combined_input = pd.concat(
    [
        dataset[['Date', 'Close', 'High', 'Low', 'Open', 'Volume']],
        future_forecast.rename(
            columns={
                'PredictedClose': 'Close'
            }
        )[[
            'Date', 'Close', 'High', 'Low', 'Open', 'Volume'
        ]]
    ],
    ignore_index=True
).sort_values('Date')
combined_input = combined_input.drop_duplicates(subset='Date', keep='last').reset_index(drop=True)
combined_input.to_csv(COMBINED_INPUT_PATH, index=False)
print(f"Data gabungan aktual + prediksi disimpan ke {COMBINED_INPUT_PATH.resolve()}")

plt.figure(figsize=(12, 5))
plt.plot(history_tail['Date'], history_tail['Close'], label='Harga Aktual', linewidth=2)
plt.plot(
    future_forecast['Date'],
    future_forecast['PredictedClose'],
    label=f'Prediksi ({forecast_horizon} hari Ke Depan)',
    marker='o',
    linewidth=2
)
plt.title(f'Harga Aktual vs Prediksi {forecast_horizon} hari Ke Depan')
plt.xlabel('Tanggal')
plt.ylabel('Harga (USD)')
plt.legend()
plt.gca().xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
plt.xticks(rotation=45)
plt.tight_layout()
plt.show()