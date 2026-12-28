import gradio as gr

import api_client


def log_in(email, password):
    token, message = api_client.login(email, password)
    return token, message, "", []


def log_out():
    return "", "Log in to ask a question.", "", []


def answer(message, history, token):
    if not token:
        return "Log in first."
    text, _ = api_client.ask(token, message)
    return text


with gr.Blocks(title="Store assistant") as page:
    token = gr.State("")
    with gr.Row():
        email = gr.Textbox(label="Email")
        password = gr.Textbox(label="Password", type="password")
        button = gr.Button("Log in")
        leave = gr.Button("Log out")
    status = gr.Markdown("Log in to ask a question.")
    chat = gr.ChatInterface(answer, additional_inputs=[token], chatbot=gr.Chatbot(render_markdown=False))
    button.click(log_in, [email, password], [token, status, password, chat.chatbot])
    leave.click(log_out, None, [token, status, password, chat.chatbot])

if __name__ == "__main__":
    page.launch()
