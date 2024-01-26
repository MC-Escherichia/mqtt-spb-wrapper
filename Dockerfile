FROM docker-repo.regeneron.regn.com/python:3.10-bullseye as dev
#FROM docker-repo.regeneron.regn.com/python:3.9-slim-buster as dev

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && \
    apt-get install -y --no-install-recommends g++ unixodbc-dev curl gnupg apt-transport-https apt-utils cifs-utils
#can't build because of dns issue with python inrelease not being signed
WORKDIR /opt/app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY setup.py /opt/app/
RUN mkdir biobank && pip install -e .
ENV NETWORK_LEVEL 4
ENV FLASK_ENV development
ENV FLASK_APP biobank/entrypoints/flask_app.py
