"""
capture window is the 24-hour period that is used to capture data for a given logical date.
"""
from datetime import UTC, date, time, datetime, timedelta 

def capture_window(logical_date: date, 
                   cutoff: time = time(4,0),
                   overlap: timedelta = timedelta(0)
                   ) -> tuple[datetime, datetime]:
    """
    Function to determine the capture window for a given logical_date
    """

    end = datetime.combine(logical_date, cutoff, tzinfo=UTC)
    start = end - timedelta(days=1) - overlap  # reach back `overlap` into the previous window

    return start, end
    