FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY . /app/backend
ENV PYTHONPATH=/app/backend
ENV LAB_FRONTEND=/app/frontend
ENV NESTPACK_DATA=/data
ENV NESTPACK_PORT=15500
EXPOSE 15500
CMD ["python", "-m", "main"]
