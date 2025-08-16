import sys
import re
import pandas as pd
import pyarrow.feather as feather

def parse_interval(interval):
    """
    Parse interval string like '1m', '5m', '2h', '1d' into (count, unit).
    Returns (int, str) suitable for pd.to_timedelta.
    """
    m = re.match(r"^(\d+)([a-zA-Z]+)$", interval.strip())
    if not m:
        raise ValueError(f"Invalid interval format: {interval}")
    count = int(m.group(1))
    unit = m.group(2).lower()
    # Map 'min' and 'm' to 'm', 'h' to 'h', 'd' to 'd', 's' to 's'
    if unit in ['m', 'min', 'minute', 'minutes']:
        unit = 'm'
    elif unit in ['h', 'hour', 'hours']:
        unit = 'h'
    elif unit in ['d', 'day', 'days']:
        unit = 'd'
    elif unit in ['s', 'sec', 'second', 'seconds']:
        unit = 's'
    else:
        raise ValueError(f"Unsupported interval unit: {unit}")
    return count, unit

def convert_bars_timeframe(input_feather, output_csv, target_interval):
    """
    Convert the 'date' column of bars data to a new interval, keeping OHLCV data unchanged.

    Args:
        input_feather (str): Path to input Feather file.
        output_csv (str): Path to output CSV file.
        target_interval (str): Interval string (e.g., '1m', '5m', '1h').
    """
    # Read feather file
    df = feather.read_feather(input_feather)
    if 'date' not in df.columns:
        raise ValueError("Input file must have a 'date' column.")

    # Ensure 'date' is datetime and sorted
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date').reset_index(drop=True)

    # Parse interval
    count, unit = parse_interval(target_interval)

    # Generate new dates: start_date + n * interval for each row
    start_date = df.loc[0, 'date']
    time_deltas = pd.to_timedelta([i * count for i in range(len(df))], unit=unit)
    df['date'] = start_date + time_deltas

    # Save to CSV
    df.to_csv(output_csv, index=False)
    print(f"Converted bars saved to {output_csv}")

if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("Usage: python timeframe_converter.py <input.feather> <output.csv> <interval>")
        print("Example: python timeframe_converter.py ETH_USDT-4h.feather ETH_USDT-1m.csv 1m")
        sys.exit(1)
    input_feather = sys.argv[1]
    output_csv = sys.argv[2]
    target_interval = sys.argv[3]
    convert_bars_timeframe(input_feather, output_csv, target_interval)
