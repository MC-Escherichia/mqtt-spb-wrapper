import threading
from loguru import logger
from flask import Flask, jsonify, redirect, request, render_template, url_for, send_from_directory
from flask_bootstrap import Bootstrap
import sys
import json
import itertools as it 
from unsbiobank.entrypoints.mqtt_eventconsumer import HiveMQSubscribe
import json
from unsbiobank.bootstrap import bootstrap

#app = Flask(__name__)

def create_app(bootstrap=bootstrap, bus=None):#bootstrap=bootstrap, bus = None):
    app = Flask(__name__, instance_relative_config=True, template_folder="./templates")
    app.secret_key = "aaaaabbbbccccdddddeeeeefffff11111222233333"
    Bootstrap(app)
    if bus == None:
        app.bus = bootstrap(app)
    else:
        app.bus = bus


    @app.route("/")
    def base():
        return {"hello world"}#render_template("home.html")#'Hello World!'


    @app.route('/wadl', methods=['POST'])
    def wadl():
        xml_data = request.get_data()
        return
        #return json_data
    
    return app

#if flask app is being run, will run subscribe (threaded) and flaskapp (main thread) at same time
if __name__ == "__main__":
    # clientsub = HiveMQSubscribe("tarpmpdapp03d", 1883, development=True)
    # clientsub.run()
    #app.run()
    create_app().run(debug=True, host='0.0.0.0') 