import pytest
from app import create_app
from engine import GrammarEngine, EngineUnavailable


@pytest.fixture
def client():
    app=create_app(GrammarEngine(checker=lambda _:{"matches":[]}))
    app.config["TESTING"]=True
    return app.test_client()


@pytest.mark.parametrize("payload",[{}, {"text":None}, {"text":33}, {"text":[]}, {"text":"  "}, ["text"], {"text":"Hello.","mode":[]}])
def test_invalid_request_shapes(client,payload):
    response=client.post("/correct",json=payload)
    assert response.status_code==400
    assert isinstance(response.get_json()["error"],str)


def test_invalid_json_and_content_type(client):
    assert client.post("/correct",data='{"text":',content_type="application/json").status_code==400
    assert client.post("/correct",data="Hello.").status_code==400


def test_unpaired_unicode_surrogate_returns_validation_error(client):
    response = client.post("/correct", data=r'{"text":"Hello \ud800."}', content_type="application/json")
    assert response.status_code == 400
    assert "Unicode" in response.get_json()["error"]


def test_text_length_limit(client):
    assert client.post("/correct",json={"text":"a"*5001}).status_code==413
    assert client.post("/correct",data=b"x"*70000,content_type="application/json").status_code==413


def test_real_response_contract_and_default_mode(client):
    response=client.post("/correct",json={"text":"The students completed their assignments."})
    assert response.status_code==200
    data=response.get_json()
    assert data["mode"]=="guarded"
    assert data["original"]==data["corrected"]
    assert data["summary"]=={"sentences":1,"applied":0,"suppressed":0}
    assert response.headers["Cache-Control"]=="no-store"


def test_engine_failure_is_actionable_503():
    class Down:
        def correct(self,*_args): raise EngineUnavailable("Start the local server.")
    client=create_app(Down()).test_client()
    response=client.post("/correct",json={"text":"Hello."})
    assert response.status_code==503
    assert "local server" in response.get_json()["error"]


def test_health_does_not_call_engine(client):
    assert client.get("/health").get_json()["status"]=="ok"
