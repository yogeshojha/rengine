"""Burp Suite, through a Montoya extension."""

from __future__ import annotations

from connectors.base import ProxyConnector, SetupStep
from shared.definitions.connectors import ConnectorKind, SetupControl


class BurpConnector(ProxyConnector):
    kind = ConnectorKind.BURP.value
    title = "Burp Suite"
    short_title = "Burp"
    client_pattern = "rengine-connector-*.jar"

    def setup(self) -> list[SetupStep]:
        return [
            SetupStep(
                title="Download the extension",
                detail="Burp Suite Community or Professional. JRE 17 or later.",
                control=SetupControl.DOWNLOAD.value,
            ),
            SetupStep(
                title="Install the Burp extension",
                detail=(
                    "In Burp, open Extensions, Installed, Add. Select Java and the "
                    "JAR file."
                ),
            ),
            SetupStep(
                title="Configure the connector endpoint and token",
                detail="In the reNgine tab, select Save and test.",
                control=SetupControl.CREDENTIALS.value,
            ),
            SetupStep(
                title="Select the target",
                detail=(
                    "Choose the target under Working on. Select Apply scope to Burp, "
                    "then enable Send captured requests to reNgine."
                ),
            ),
        ]
