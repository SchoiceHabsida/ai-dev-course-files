import streamlit as st

import api_client

st.title("Store assistant")

if "token" not in st.session_state:
    st.session_state.token = ""
    st.session_state.messages = []


def log_out():
    st.session_state.token = ""
    st.session_state.messages = []


if not st.session_state.token:
    with st.form("login"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        sent = st.form_submit_button("Log in")
    if sent:
        token, message = api_client.login(email, password)
        if token:
            st.session_state.token = token
            st.rerun()
        st.error(message)
    st.stop()

st.button("Log out", on_click=log_out)

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.text(message["content"])

question = st.chat_input("Your question")
if question:
    with st.chat_message("user"):
        st.text(question)
    with st.spinner("The assistant works ..."):
        answer, logged_in = api_client.ask(st.session_state.token, question)
    if not logged_in:
        log_out()
        st.error(answer)
        st.stop()
    with st.chat_message("assistant"):
        st.text(answer)
    st.session_state.messages.append({"role": "user", "content": question})
    st.session_state.messages.append({"role": "assistant", "content": answer})
