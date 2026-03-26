from threading import Thread
from loguru import logger
from flask import Flask, jsonify, redirect, request, render_template, url_for, send_from_directory
from flask_bootstrap import Bootstrap
from icecream import ic
import requests
import sys
import json
import itertools as it 
import json
from websockets.sync.client import connect
from unsbiobank.adapters.biobankapi import BiobankWebSocket_1
from unsbiobank import bootstrap #import bootstrap
import asyncio
#use Flask endpoint mainly as event listener for now

def create_app(bus=None):#bootstrap=bootstrap, bus = None):
    app = Flask(__name__, instance_relative_config=True)
    app.secret_key = "aaaaabbbbccccdddddeeeeefffff11111222233333"
    #Bootstrap(app)
    if bus == None:
        app.bus = bootstrap.bootstrap(app)
        # with app.bus.ask('uow') as uow:
        #     ws = BiobankWebSocket_1(uow = uow)
    else:
        app.bus = bus
        coroutines = asyncio.sleep(1) # if passed a bus, no coroutines are initialized


    @app.route("/")
    def base():
        return "hello world"


    @app.route("/import")
    def storeplate():
        
        with app.bus.ask('uow') as uow:
            #uow.mqttpub.publish_test_import()
            uow.spblistener.publish_spb_import()
        return "Testing import now"#render_template("home.html")#'Hello World!'

    @app.route('/export')
    def export():
        with app.bus.ask('uow') as uow:
            uow.spblistener.publish_spb_export()
        
        return "Testing export now"
    
    @app.route('/pick')
    def pick():
        with app.bus.ask('uow') as uow:
            uow.spblistener.publish_spb_pick()
        
        return "Testing pick now"
    
    # Valid target locations for multi-pick operations (check and add more as necessary)
    VALID_PICK_LOCATIONS = {
        "Interface1", "Interface2", #these are translated by the handler
        "Interface11", "Interface12", "Interface21", "Interface22",
        "Storage11", "Storage12", "Storage21", "Storage22",
    }

    @app.route('/pick/multi')
    def multi_pick():
        with app.bus.ask('uow') as uow:
            uow.spblistener.publish_spb_multi_pick()
        
        return "Testing multi pick now"

    @app.route('/pick/multi/<location>')
    def multi_pick_to_location(location):
        if location not in VALID_PICK_LOCATIONS:
            return jsonify({
                "error": f"Invalid location: '{location}'",
                "valid_locations": sorted(VALID_PICK_LOCATIONS),
            }), 400

        with app.bus.ask('uow') as uow:
            uow.spblistener.publish_spb_multi_pick(target=location)

        return jsonify({
            "status": "ok",
            "message": f"Multi pick queued to {location}",
        }), 200
    
    # Grab event listener POST data from Liconic and send
    # Whole message to UNS (from eks dev to local/prod deployment use)
    # and have local dev servers be able to grab
    # the same msgs as readbacks for processing 
    #NOTE: Event Listener for TTLS...153
    @app.route('/eventlistener', methods=['POST'])
    def eventlistener():
        #change this if we need to change the device indicator for detecting hostnames
        device = "sim153"
        # Accept JSON or form data
        if request.is_json:
            data = request.get_json()
            logger.info(f"Received JSON event: {data}")
        else:
            data = request.data.decode('utf-8').replace("\n", "").replace("\r", "")
            logger.info(f"Received raw event: {data}")
        payload = json.dumps({"data": str(data), "device": device})
        with app.bus.ask('uow') as uow:
            uow.spblistener.publish_event_listener_msg(payload, device=device)
        logger.info(payload)
        return jsonify({"status": "received", "data": data}), 200
    
    #NOTE: Event Listener for TTLS...071
    @app.route('/eventlistener071', methods=['POST'])
    def eventlistener071():
        device = "sim071"
        # Accept JSON or form data
        if request.is_json:
            data = request.get_json()
            logger.info(f"Received JSON event: {data}")
        else:
            data = request.data.decode('utf-8').replace("\n", "").replace("\r", "")
            logger.info(f"Received raw event: {data}")
        payload = json.dumps({"data": str(data), "device": device})
        with app.bus.ask('uow') as uow:
            uow.spblistener.publish_event_listener_msg(payload, device=device)
        return jsonify({"status": "received", "data": data}), 200
    
    #Posts and receives data to/from Liconic and moves to handlers for processing
    @app.route('/getjobs')#, methods=['GET'])
    def getjobs():
        response = requests.get('http://TTLSWNPR149071:8080/Scheduler/webresources/scheduler/jobs')
        # response = requests.get('http://TTLSWNPR149153:8080/content/webresources/xml/labware')        
        logger.info(response.content.decode('utf-8'))
        # return response.content.decode()
        return f"<textarea>{response.content.decode('utf-8')}</textarea>"
    
    #Posts and receives data to/from Liconic and moves to handlers for processing
    @app.route('/getuserjobs')#, methods=['GET'])
    def getuserjobs():
        response = requests.get('http://TTLSWNPR149071:8080/Scheduler/webresources/scheduler/jobs/userid/PMPDBiobank_user')
        
        logger.info(response.content.decode('utf-8'))
        # return response.content.decode()
        return f"<textarea>{response.content.decode('utf-8')}</textarea>"
    
    @app.route('/logs')
    def show_logs():
        try:
            with open('unsbiobank/entrypoints/static/log.txt', 'r') as file:
                content = file.read()
            return f"<pre>{content}</pre>"
        except FileNotFoundError:
            return "Log file not found."
    
    # def async_run(*args,**kwargs):
    #     all_routines = ic(coroutines + [ asyncio.to_thread(app.run(*args, **kwargs))] )
    #     return asyncio.run(asyncio.gather(
    #         *all_routines
    # ))

    #app.async_run = async_run
    return app

#if flask app is being run, will run subscribe (threaded) and flaskapp (main thread) at same time

def runflask():
    create_app().run(use_reloader=False, debug=False, host='0.0.0.0')

def rungunicorn():
    import os
    from gunicorn.app.base import BaseApplication

    class BiobankApplication(BaseApplication):
        def __init__(self, app_factory, options=None):
            self.options = options or {}
            self.app_factory = app_factory
            super().__init__()

        def load_config(self):
            for key, value in self.options.items():
                self.cfg.set(key, value)

        def load(self):
            return self.app_factory()

    options = {
        "bind": os.getenv("GUNICORN_BIND", "0.0.0.0:443"),
        "workers": 1,
        "certfile": os.getenv("TLS_CERTFILE", "/etc/ssl/certs/biobank.crt"),
        "keyfile": os.getenv("TLS_KEYFILE", "/etc/ssl/private/biobank.key"),
        "accesslog": "-",
        "errorlog": "-",
        "loglevel": os.getenv("GUNICORN_LOG_LEVEL", "info"),
        "timeout": 120,
        "graceful_timeout": 30,
    }

    BiobankApplication(create_app, options).run()

if __name__ == "__main__":
    create_app().run(use_reloader=False, debug=True, host='0.0.0.0')
