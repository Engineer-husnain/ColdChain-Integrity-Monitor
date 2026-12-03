import dash
from dash import dcc, html, Input, Output, callback
import dash_bootstrap_components as dbc

# Initialize the Dash app with a sleek Bootstrap theme
app = dash.Dash(__name__, external_stylesheets=[dbc.themes.FLATLY])
app.title = "ColdChain Integrity Monitor"

# Define the UI Layout
app.layout = dbc.Container([
    dbc.Row([
        dbc.Col([
            html.H2("❄️ ColdChain Integrity Monitor", className="text-primary mt-4 fw-bold"),
            html.P("CE-303 Complex Engineering Problem | Live Telemetry & Risk Dashboard", className="text-muted"),
            html.Hr()
        ])
    ]),

    dbc.Row([
        dbc.Col([
            dbc.Alert("✅ Plotly Dash is successfully installed and running!", color="success")
        ])
    ]),

    # Interactive Test Card
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardHeader("Quick Threshold Test (Reactive Callback)"),
                dbc.CardBody([
                    html.Label("Select Safe Vaccine Target Temperature (°C):", className="fw-bold mb-2"),
                    dcc.Slider(
                        id="temp-slider",
                        min=2.0,
                        max=8.0,
                        step=0.5,
                        value=5.0,
                        marks={i: f"{i}°C" for i in range(2, 9)}
                    ),
                    html.Div(id="slider-output", className="mt-3 fs-5 text-dark")
                ])
            ], className="shadow-sm")
        ], md=8)
    ], className="mt-3")
], fluid=True)

# Reactive Callback Function (Runs ONLY when the slider moves)
@callback(
    Output("slider-output", "children"),
    Input("temp-slider", "value")
)
def update_threshold_display(selected_temp):
    return f"Current target threshold set to: {selected_temp} °C"

if __name__ == "__main__":
    app.run(debug=True)