# Read the current page with AI ReadBridge

[Download ReadBridge-Extension.zip](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/ReadBridge-Extension.zip) · [Chinese guide](EXTENSION.md)

The extension reads the active browser tab when you open it. You can preview, copy, share or save text without running a server. The popup uses Chinese when your preferred browser language starts with `zh` and English otherwise. The original text stays in its original language.

## Install on a desktop

Unzip the download. If you cloned the repository, use [extension/web](../extension/web/) instead. Select the folder containing `manifest.json`.

- **Chrome** — Open `chrome://extensions`, enable **Developer mode**, choose **Load unpacked**, then select the folder.
- **Safari on Mac** — In **Settings → Advanced**, enable developer features. In **Settings → Developer**, choose **Add Temporary Extension** and select the folder. [Apple's guide](https://developer.apple.com/documentation/safariservices/running-your-safari-web-extension) explains temporary installation and signing.

Open a post or article you have permission to read. Expand the full text and wait for the last paragraph and images. Open AI ReadBridge from the toolbar and allow access to this page. Check the ending before sharing. If content is missing, return to the article and choose **Read again** once it loads. **Share** appears only where the browser supports system sharing.

## Export Markdown on a Mac

1. Start the [local service](../README.en.md) from the repository root with `./start.command`.
2. In the popup, open **Connect to Mac**. Verify the default destination is `127.0.0.1:8765`. Enter the pairing code from `.local/pairing.txt` in your project folder. In Finder, press **Command + Shift + .** to show hidden files.
3. Choose **Send to Mac for Markdown**. Check the status and warnings. Use **Copy Markdown**, **Save file** or **Open local reader**.

Only the send button transfers the cleaned page fragment and source URL to your service. The extension does not read browser cookies. It removes forms, scripts and most URL parameters. Some media links may stop working. Visible text and URL paths can still contain private information. The optional **Remember on this device** setting stores the code unencrypted in extension storage. Uncheck it to remove the saved code.

## Safari on iPhone

The ZIP is for desktop installation. For iPhone, the simplest route is the [Shortcuts guide](../README.en.md). An X app share link does not give Safari access to the app's rendered page.

To test the Safari extension on a device, use Xcode on a Mac. On trusted Wi-Fi, start the service with `./start.command --lan`. Run `./extension/package-safari.command 192.168.1.42` with your Mac's actual private IPv4 address in place of the example. Open the generated Xcode project, select **ReadBridge (iOS)**, configure signing for both targets and follow [Apple's device instructions](https://developer.apple.com/documentation/safariservices/running-your-safari-web-extension). Rebuild if the address changes. Local HTTP traffic includes the pairing code and article in clear text. Avoid public networks and port forwarding.

The [offline tests](../tests/test_extension_popup.py) use temporary Chromium profiles and simulated HTTP responses. They do not verify installation in Safari or delivery to a specific app on iPhone.
