"""Working with the services outside OpenMagpie. The app keeps what an
account saves to reach each one (`Connection`: settings in the clear,
secrets in the vault; `ConnectionService`, `/v1/connections`) and, a package
per service (`openbower/`), the only code that knows that service: its API
client, its connection's check, its shapes and errors, and the translation
to and from our abstractions."""
