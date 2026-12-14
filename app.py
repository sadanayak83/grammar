"""Flask application for the grammar correction assignment."""
from __future__ import annotations
import os
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge
from engine import GrammarEngine, EngineUnavailable


MAX_CHARACTERS = 5000


def create_app(engine=None):
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=64 * 1024)
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    app.extensions["grammar_engine"] = engine if engine is not None else GrammarEngine()

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/health")
    def health():
        return jsonify(status="ok", service="grammar-correction", engine="local LanguageTool", max_characters=MAX_CHARACTERS)

    @app.post("/correct")
    def correct():
        if not request.is_json:
            return jsonify(error="Send a JSON object with Content-Type: application/json."), 400
        try:
            body = request.get_json()
        except BadRequest:
            return jsonify(error="The request body is not valid JSON."), 400
        if not isinstance(body, dict):
            return jsonify(error="The JSON body must be an object."), 400
        text = body.get("text")
        if not isinstance(text, str):
            return jsonify(error="The text field must be a string."), 400
        if not text.strip():
            return jsonify(error="Enter at least one English sentence."), 400
        if len(text) > MAX_CHARACTERS:
            return jsonify(error="Text must contain no more than 5,000 characters."), 413
        if "\x00" in text:
            return jsonify(error="Text must not contain null characters."), 400
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            return jsonify(error="The text contains an invalid Unicode character."), 400
        mode = body.get("mode", "guarded")
        if not isinstance(mode, str) or mode not in {"basic", "guarded"}:
            return jsonify(error="Mode must be guarded or basic."), 400
        try:
            return jsonify(app.extensions["grammar_engine"].correct(text, mode))
        except EngineUnavailable as exc:
            return jsonify(error=str(exc)), 503

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_error):
        return jsonify(error="Request body is too large; the text limit is 5,000 characters."), 413

    @app.after_request
    def response_headers(response):
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="same-origin"
        response.headers["Cache-Control"]="no-store"
        return response

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5057")), debug=False)
