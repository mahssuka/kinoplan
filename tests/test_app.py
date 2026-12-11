import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
import streamlit as st
from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
API_URL = "https://api.themoviedb.org/3/discover/movie"


def api_response(payload=None, status=200):
    response = requests.Response()
    response.url = API_URL
    response.status_code = status
    response.encoding = "utf-8"
    response._content = json.dumps(payload).encode("utf-8")
    return response


class KinoPlanTests(unittest.TestCase):
    def setUp(self):
        for patcher in (
            patch("dotenv.load_dotenv"),
            patch.dict(os.environ, {"TMDB_TOKEN": "mock-token"}),
            patch("requests.sessions.Session.request", side_effect=AssertionError("Только моки")),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.get = self.enterContext(patch("requests.get"))
        self.image = self.enterContext(patch("streamlit.image", wraps=st.image))
        self.app = AppTest.from_file(str(APP_PATH)).run()
        self.assertFalse(self.app.exception)
        self.get.assert_not_called()

    def click(self, label):
        next(button for button in self.app.button if button.label == label).click().run()
        self.assertFalse(self.app.exception)

    def test_api_filters_cards_and_full_json(self):
        movies = [
            {
                "id": number + 20,
                "title": f"Фильм {number}",
                "poster_path": "/poster.jpg",
                "release_date": "2018-03-16",
                "vote_average": 8.0,
                "vote_count": 1540,
                "overview": "Краткое описание.",
            }
            for number in range(4)
        ]
        payload = {"results": movies, "page": 1}
        self.get.return_value = api_response(payload)
        self.app.selectbox[0].select("Посмотреть что-то про будущее")
        self.app.selectbox[2].select("По зрительской оценке")
        self.app.slider[0].set_value(7.5)
        self.app.slider[1].set_value((2015, 2020))
        self.click("Найти фильмы")

        self.get.assert_called_once()
        self.assertEqual(self.get.call_args.args, (API_URL,))
        kwargs = self.get.call_args.kwargs
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer mock-token")
        self.assertEqual(kwargs["timeout"], 10)
        self.assertEqual(kwargs["params"], {
            "language": "ru-RU",
            "include_adult": "false",
            "sort_by": "vote_average.desc",
            "with_genres": "878",
            "vote_average.gte": 7.5,
            "vote_count.gte": 200,
            "primary_release_date.gte": "2015-01-01",
            "primary_release_date.lte": "2020-12-31",
        })
        self.assertEqual([item.value for item in self.app.subheader], ["Фильм 0", "Фильм 1", "Фильм 2"])
        self.assertEqual(self.image.call_count, 3)
        self.assertIn("Голосов на TMDB — 1 540", [item.value for item in self.app.caption])
        self.assertEqual(json.loads(self.app.json[0].value), payload)
        self.assertIn("not endorsed or certified by TMDB", self.app.caption[-1].value)

    def test_saved_list_and_film_link(self):
        movie = {"id": 42, "title": "Фильм для списка"}
        self.get.return_value = api_response({"results": [movie]})
        self.click("Найти фильмы")
        self.assertEqual(self.app.link_button[0].proto.url, "https://www.themoviedb.org/movie/42")
        self.click("Добавить на потом")
        self.assertEqual(self.app.session_state.saved_movies, {42: movie})
        self.click("Убрать")
        self.assertEqual(self.app.session_state.saved_movies, {})
        self.get.assert_called_once()

    def test_family_and_missing_movie_fields(self):
        self.app.selectbox[1].select("С семьёй")
        self.get.return_value = api_response({"results": [{"release_date": None, "vote_average": None}]})
        self.click("Найти фильмы")
        self.assertEqual(self.get.call_args.kwargs["params"]["with_genres"], "10751|16")
        self.image.assert_not_called()
        self.assertIn("год неизвестен · нет оценки", [item.value for item in self.app.caption])
        self.assertIn("Описание отсутствует.", [item.value for item in self.app.markdown])

    def test_empty_results(self):
        self.get.return_value = api_response({"results": []})
        self.click("Найти фильмы")
        self.assertIn("Ничего не найдено", self.app.warning[0].value)
        self.assertEqual(json.loads(self.app.json[0].value), {"results": []})

    def test_http_errors(self):
        for status in (401, 429, 503):
            with self.subTest(status=status):
                self.get.return_value = api_response(status=status)
                self.click("Найти фильмы")
                self.assertIn(str(status), self.app.error[0].value)

    def test_missing_token(self):
        with patch.dict(os.environ, {"TMDB_TOKEN": ""}):
            self.click("Найти фильмы")
        self.assertIn("API Read Access Token", self.app.error[0].value)
        self.get.assert_not_called()

    def test_network_failure(self):
        self.get.side_effect = requests.exceptions.ConnectionError("offline")
        self.click("Найти фильмы")
        self.assertIn("подключение к интернету", self.app.error[0].value)

    def test_invalid_json(self):
        response = api_response()
        response._content = b"<html>"
        self.get.return_value = response
        self.click("Найти фильмы")
        self.assertIn("прочитать как JSON", self.app.error[0].value)
