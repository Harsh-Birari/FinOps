FROM python:3.12-slim

WORKDIR /app

# Copy requirements and install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code and config
COPY app/ ./app/
COPY config/ ./config/
COPY main.py .

# Create target directories
RUN mkdir -p database logs reports dashboards

# Default command starts the scheduler daemon
CMD ["python", "main.py", "--schedule"]
