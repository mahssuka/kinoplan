import os
from datetime import date
from pathlib import Path

import requests
import streamlit as st
from dotenv import load_dotenv


API_URL = "https://api.themoviedb.org/3/discover/movie"
POSTER_BASE = "https://image.tmdb.org/t/p/w342"
MOVIE_PAGE = "https://www.themoviedb.org/movie/"
MOODS = {
    "Расслабиться": "35",
    "Пощекотать нервы": "27|53",
    "Отправиться в приключение": "12|28",
    "Посмотреть что-то про будущее": "878",
}
FAMILY = "С семьёй"
SORT_ORDERS = {
    "По популярности": "popularity.desc",
    "По зрительской оценке": "vote_average.desc",
}


def get_movies(mood, company, min_rating, years, order):
    load_dotenv(Path(__file__).with_name(".env"))
    token = os.getenv("TMDB_TOKEN", "").strip()
    if not token:
        raise ValueError("Добавь API Read Access Token в файл .env рядом с app.py.")

    start_year, end_year = years
    end_date = min(date(end_year, 12, 31), date.today())
    params = {
        "language": "ru-RU",
        "include_adult": "false",
        "sort_by": SORT_ORDERS[order],
        "with_genres": "10751|16" if company == FAMILY else MOODS[mood],
        "vote_average.gte": min_rating,
        "vote_count.gte": 200,
        "primary_release_date.gte": f"{start_year}-01-01",
        "primary_release_date.lte": end_date.isoformat(),
    }
    headers = {"Authorization": f"Bearer {token}", "accept": "application/json"}
    response = requests.get(API_URL, headers=headers, params=params, timeout=10)
    response.raise_for_status()
    try:
        data = response.json()
    except ValueError:
        raise ValueError("Ответ TMDB не удалось прочитать как JSON.") from None
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list) or not all(isinstance(movie, dict) for movie in results):
        raise ValueError("В ответе TMDB нет корректного списка фильмов.")
    return results[:3], data


def search_movies(mood, company, min_rating, years, order):
    st.session_state.pop("last_result", None)
    try:
        st.session_state.last_result = get_movies(mood, company, min_rating, years, order)
    except requests.exceptions.HTTPError as error:
        status = error.response.status_code
        messages = {
            401: "Ошибка 401. Проверь токен TMDB в файле .env.",
            429: "Ошибка 429. TMDB ограничил частоту запросов. Попробуй позже.",
        }
        st.error(messages.get(status, f"TMDB вернул ошибку HTTP {status}."))
    except requests.exceptions.Timeout:
        st.error("TMDB не ответил вовремя. Попробуй ещё раз.")
    except requests.exceptions.RequestException:
        st.error("Не удалось связаться с TMDB. Проверь подключение к интернету.")
    except ValueError as error:
        st.error(str(error))


def render_movie(movie, position):
    poster, details = st.columns([1, 3])
    with poster:
        if movie.get("poster_path"):
            st.image(POSTER_BASE + movie["poster_path"], width=130)
        else:
            st.caption("Постер отсутствует")
    with details:
        st.subheader(movie.get("title") or "Без названия")
        year = (movie.get("release_date") or "")[:4] or "год неизвестен"
        rating = movie.get("vote_average")
        rating_text = f"{rating:.1f} из 10" if rating is not None else "нет оценки"
        st.caption(f"{year} · {rating_text}")
        votes = movie.get("vote_count")
        if votes is not None:
            st.caption(f"Голосов на TMDB — {votes:,}".replace(",", " "))
        st.write(movie.get("overview") or "Описание отсутствует.")

        movie_id = movie.get("id")
        if type(movie_id) is int and movie_id > 0:
            st.link_button("Открыть на TMDB", f"{MOVIE_PAGE}{movie_id}")
            saved = st.session_state.saved_movies
            if movie_id in saved:
                st.caption("В списке «На потом»")
            elif st.button("Добавить на потом", key=f"save_{position}_{movie_id}"):
                saved[movie_id] = movie
                st.rerun()
    st.divider()


def render_saved():
    saved = st.session_state.saved_movies
    if not saved:
        st.info("Добавь фильм из подборки, чтобы он появился в этом списке.")
    for movie_id, movie in saved.items():
        title, remove = st.columns([4, 1])
        title.write(movie.get("title") or "Без названия")
        if remove.button("Убрать", key=f"remove_{movie_id}"):
            del saved[movie_id]
            st.rerun()


def main():
    st.set_page_config(page_title="КиноПлан", page_icon="🎞️", layout="wide")
    if "saved_movies" not in st.session_state:
        st.session_state.saved_movies = {}

    current_year = date.today().year
    with st.sidebar:
        st.header("Настроить подбор")
        with st.form("filters"):
            mood = st.selectbox("Настроение", list(MOODS))
            company = st.selectbox("Компания", ["Самостоятельно", "С друзьями", FAMILY])
            min_rating = st.slider("Рейтинг от", 5.0, 9.0, 7.0, 0.1)
            years = st.slider("Годы выпуска", 1980, current_year, (2000, current_year))
            order = st.selectbox("Порядок выдачи", list(SORT_ORDERS))
            if st.form_submit_button("Найти фильмы", type="primary"):
                search_movies(mood, company, min_rating, years, order)

    st.title("🎞️ КиноПлан")
    results_tab, saved_tab = st.tabs(["Подборка", "На потом"])
    with results_tab:
        if "last_result" not in st.session_state:
            st.info("Выбери фильтры слева и нажми «Найти фильмы».")
        else:
            movies, raw_data = st.session_state.last_result
            if not movies:
                st.warning("Ничего не найдено. Снизь рейтинг или расширь диапазон лет.")
            for position, movie in enumerate(movies):
                render_movie(movie, position)
            with st.expander("Посмотреть сырой ответ API"):
                st.json(raw_data)
    with saved_tab:
        render_saved()

    st.caption("This product uses the TMDB API but is not endorsed or certified by TMDB.")


if __name__ == "__main__":
    main()
