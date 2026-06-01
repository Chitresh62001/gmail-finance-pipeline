#!/bin/bash

#Stop consumer
pkill -f consumer.py

#Stop docker containers
docker stop kafka
docker stop postgres

#stop API
pkill -f app.py
