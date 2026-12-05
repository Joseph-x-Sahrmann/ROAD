# use a lightweight python image for the incident collector
FROM python:3.11-slim

WORKDIR /app

# install dependencies before the code so docker can reuse this layer
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

# copy the existing ROAD collector into the image
COPY IRIS_INC_Daemon/iris_incident_daemon.py .

CMD ["python", "-u", "iris_incident_daemon.py"]
