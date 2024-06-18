import threading
from loguru import logger
from flask import Flask, jsonify, redirect, request, render_template, url_for, send_from_directory
from flask_bootstrap import Bootstrap
import requests
import sys
import json
import itertools as it 
import json
from unsbiobank import bootstrap #import bootstrap
#use Flask endpoint mainly as event listener for now

def create_app(bus=None):#bootstrap=bootstrap, bus = None):
    app = Flask(__name__, instance_relative_config=True)
    app.secret_key = "aaaaabbbbccccdddddeeeeefffff11111222233333"
    #Bootstrap(app)
    if bus == None:
        app.bus = bootstrap.bootstrap(app)
    else:
        app.bus = bus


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
    
    
    #Posts and receives data to/from Liconic and moves to handlers for processing
    @app.route('/wadl')#, methods=['GET'])
    def wadl():
        #getting list of plates in partition x:
        response = requests.get('http://TTLSWNPR149153:8080/content/webresources/xml/partitions/Storage1')
        logger.info(response.content.decode('utf-8'))
        return response.content.decode('utf-8')
    
    return app

#if flask app is being run, will run subscribe (threaded) and flaskapp (main thread) at same time

def runflask():
    create_app().run(use_reloader=False, debug=False, host='0.0.0.0')

if __name__ == "__main__":
    create_app().run(use_reloader=False, debug=True, host='0.0.0.0')
