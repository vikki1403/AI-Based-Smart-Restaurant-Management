from datetime import datetime, timedelta
from app.models import Table, QueueEntry

# Standard dining pace benchmarks by party size (in minutes)
DINING_DURATION_BENCHMARKS = {
    1: 30,
    2: 40,
    3: 50,
    4: 55,
    5: 65,
    6: 75,
    7: 85,
    8: 95
}

def get_best_available_table(party_size):
    """
    Identify and recommend the optimal available table matching party size.
    STRICT RULES:
    - Only tables with status 'Available' are matched.
    - Tables with status 'Occupied', 'Needs Cleaning', or 'Reserved' are NEVER matched.
    - Matches table capacity >= party_size while minimizing wasted seats.
    """
    available_tables = Table.query.filter(
        Table.status == 'Available',
        Table.capacity >= party_size
    ).order_by(Table.capacity.asc()).all()

    return available_tables[0] if available_tables else None


def estimate_waiting_time(party_size, exclude_entry_id=None):
    """
    Transparent Waiting-Time Estimation System.
    Uses real-time table monitoring data (occupancy status, seated elapsed time, and queue velocity).
    
    Calculation Methodology:
    1. If a matching table is currently AVAILABLE (status='Available'):
       -> Estimated Wait: 0 - 5 minutes (Immediate Seating Available).
    2. If all matching tables are OCCUPIED or NEED CLEANING:
       -> Calculates elapsed dining time from Table.seated_at.
       -> Computes remaining dining minutes: max(5, BenchmarkedDuration - ElapsedSeatedTime).
       -> Adds cumulative queueing delay based on waiting parties ahead in the queue.
    3. Incorporates day-of-week and peak hour rush factors.
    """
    now = datetime.utcnow()
    day_of_week = now.weekday()
    hour_of_day = now.hour

    # Queue position
    waiting_query = QueueEntry.query.filter(QueueEntry.status.in_(['Waiting', 'Notified']))
    if exclude_entry_id:
        waiting_query = waiting_query.filter(QueueEntry.id != exclude_entry_id)
    waiting_ahead = waiting_query.filter(QueueEntry.party_size <= party_size + 2).count()
    queue_pos = waiting_ahead + 1

    # Check for immediate available table
    best_avail = get_best_available_table(party_size)
    if best_avail and queue_pos == 1:
        est_minutes = 2
        est_seating = (now + timedelta(minutes=est_minutes)).strftime('%H:%M')
        return {
            'estimated_wait_minutes': est_minutes,
            'queue_position': queue_pos,
            'estimated_seating_time': est_seating,
            'recommended_table': best_avail,
            'expected_next_table': f"Table {best_avail.table_number} ({best_avail.zone}) - Ready Now",
            'is_immediate': True,
            'method': 'Real-Time Table Matcher (Immediate Seating Available)'
        }

    # Inspect all candidate tables capable of seating this party
    candidate_tables = Table.query.filter(Table.capacity >= party_size).all()
    benchmark_duration = DINING_DURATION_BENCHMARKS.get(min(party_size, 8), 90)

    remaining_times = []
    expected_table_labels = []

    for t in candidate_tables:
        if t.status == 'Available':
            remaining_times.append(5)
            expected_table_labels.append(f"{t.table_number} (Available)")
        elif t.status == 'Needs Cleaning':
            # Cleaning turnaround estimate (approx 5-8 mins)
            rem_cleaning = max(3, 8 - (int((now - t.vacated_at).total_seconds() / 60) if t.vacated_at else 0))
            remaining_times.append(rem_cleaning)
            expected_table_labels.append(f"{t.table_number} (Sanitizing ~{rem_cleaning}m)")
        elif t.status == 'Occupied' and t.seated_at:
            elapsed = int((now - t.seated_at).total_seconds() / 60)
            rem_dining = max(8, benchmark_duration - elapsed)
            remaining_times.append(rem_dining)
            expected_table_labels.append(f"{t.table_number} (~{rem_dining}m left)")
        else:
            remaining_times.append(25)

    base_min = min(remaining_times) if remaining_times else 20

    # Add queue queueing pacing (each party ahead for similar capacity adds ~10-12 mins)
    queue_delay = waiting_ahead * 10

    # Peak rush factor (Dinner 19:00 - 21:00 or Friday/Saturday adds 15%)
    rush_mult = 1.20 if (hour_of_day in [19, 20, 21] or day_of_week in [4, 5]) else 1.0

    final_est = int((base_min + queue_delay) * rush_mult)
    final_est = max(5, final_est)
    est_seating_time = (now + timedelta(minutes=final_est)).strftime('%H:%M')

    expected_next = expected_table_labels[0] if expected_table_labels else "Next Available Floor Table"

    return {
        'estimated_wait_minutes': final_est,
        'queue_position': queue_pos,
        'estimated_seating_time': est_seating_time,
        'recommended_table': best_avail,
        'expected_next_table': expected_next,
        'is_immediate': False,
        'method': 'Transparent Rule-Based Turnover Pacing & Queue Velocity'
    }

