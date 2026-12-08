# Hugging Face Docker Space running Streamlit.
# HF Spaces docs: the Streamlit SDK is deprecated; use a Docker Space instead.
FROM python:3.12-slim

# HF runs the container as user ID 1000; create that user to avoid permission issues.
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR $HOME/app

COPY --chown=user requirements.txt .
RUN pip install --user -r requirements.txt

COPY --chown=user app.py .

EXPOSE 8501

# XSRF/CORS are disabled because HF shows the app inside an iframe on huggingface.co
# (https://huggingface.co/docs/hub/spaces-cookie-limitations).
CMD ["streamlit", "run", "app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true", \
     "--server.enableCORS=false", \
     "--server.enableXsrfProtection=false", \
     "--server.fileWatcherType=none", \
     "--browser.gatherUsageStats=false"]
