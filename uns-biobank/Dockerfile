FROM docker-repo.regeneron.regn.com/python:3.10-bullseye as dev
#FROM docker-repo.regeneron.regn.com/python:3.9-slim-buster as dev

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && \
    apt-get install -y --no-install-recommends g++ unixodbc-dev curl gnupg apt-transport-https apt-utils cifs-utils
WORKDIR /opt/app
COPY requirements.txt /opt/app/
ADD sys/zscaler.crt /opt/app/sys/zscaler.crt
RUN pip3 config set global.cert /opt/app/sys/zscaler.crt
COPY requirements.txt /opt/app/
RUN sed -i -e '/unsbiobank/d' -e '/^-e/d' requirements.txt && pip3 install --trusted-host pypi.org --trusted-host pypi.python.org --trusted-host=files.pythonhosted.org --cert /opt/app/sys/zscaler.crt -r requirements.txt
COPY setup.py /opt/app/
RUN mkdir unsbiobank && pip install -e .
ENV NETWORK_LEVEL 4
ENV FLASK_ENV development
ENV FLASK_APP unsbiobank/entrypoints/flask_app.py
ENTRYPOINT ["/bin/bash", "-c", "waitress-serve --port 80 --call 'unsbiobank.entrypoints.flask_app:create_app'"]