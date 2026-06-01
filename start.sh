#!/bin/bash

# Activate the Environment
source ./.venv/bin/activate

sleep 2

#Start docker containers
docker start kafka
docker start postgres

sleep 70

#Start backend api
cd dashboard
nohup python app.py > backend.log  2>&1 &

sleep 10

#Start kafka consumer
cd ..
nohup python consumer.py > kafkadata/kafka.log 2>&1 &

#Start ngrok server
ngrok http 127.0.0.1:8000

