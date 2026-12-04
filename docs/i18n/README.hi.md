<div align="center">

<img src="../logo.svg" alt="Grok-map" width="112">

# Grok-map

**AI का लिखा वह कोड ढूँढें जिसे आपकी टीम में कोई नहीं समझता, और छोटे-छोटे क्विज़ से यह कर्ज़ चुकाएँ।**

[![PyPI](https://img.shields.io/pypi/v/grokmap-mcp?label=pypi&color=blue)](https://pypi.org/project/grokmap-mcp/)
[![VS Code](https://vsmarketplacebadges.dev/version-short/aadithya-kl.grokmap.svg?label=VS%20Code&color=0098FF)](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-io.github.Aadithya--kl%2Fgrokmap-6e56cf)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.Aadithya-kl/grokmap)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Русский](README.ru.md) · **हिन्दी** · [தமிழ்](README.ta.md)

<img src="../demo.gif" alt="Grok-map" width="900">

</div>

> यह अंग्रेज़ी README का अनुवाद है। कमांड, CI और कॉन्फ़िगरेशन का पूरा संदर्भ [अंग्रेज़ी README](../../README.md) में है। अनुवाद में ग़लती दिखी? [सुधार भेजें](https://github.com/Aadithya-kl/grokmap/blob/main/CONTRIBUTING.md#translations)।

---

आज हम जो कोड शिप करते हैं, उसका बड़ा हिस्सा कोडिंग एजेंट लिखते हैं। टेस्ट पास हो जाते हैं, diff साफ़ दिखता है, और वह merge हो जाता है। एक महीने बाद रात 2 बजे कुछ टूटता है, और टीम में कोई नहीं बता पाता कि वह मॉड्यूल काम कैसे करता है।

इस अंतर का एक नाम है: **समझ का कर्ज़** (comprehension debt), यानी आपके सिस्टम में कितना कोड है और उसमें से कितना सच में कोई समझता है, इन दोनों का फ़र्क़। यह न linter में दिखता है, न कवरेज में, न कोड रिव्यू डैशबोर्ड में।

**Grok-map इसे मापता है।** यह आपकी रिपॉज़िटरी की हर लाइन को उस कमिट तक ले जाता है जिसने उसे लिखा, AI एजेंट के बनाए कमिट पहचानता है (Claude Code, Copilot, Cursor, Codex, Aider, Devin, Gemini…), और उन्हें एक साझा लेजर से मिलाता है जिसमें दर्ज है कि किसने उस कोड को समझने का *प्रमाण दिया* है। फिर यह आपके लिए एक नक्शा बनाता है।

```
$ grokmap status
Grok-map · shopcart @ c3088b29ff

  Comprehension debt   34.5%
  Lines scanned        255 in 12 files
  Written by AI        218 lines (85.5%)  — claude 141, copilot 56, cursor 21
    understood         83  (38%)
    fading             21
    skimmed            73
    nobody checked     41
  Critical paths       40.7% debt over 86 lines
  Understood by        alex@example.com (53), priya@example.com (51)
```

## कर्ज़ कैसे चुकाएँ: आपका एजेंट आपका क्विज़ लेता है

Grok-map के साथ एक **एजेंट स्किल** आती है। जब आपका कोडिंग एजेंट कुछ बड़ा लिख लेता है, तो वह ठीक उन्हीं लाइनों पर दो मिनट का क्विज़ ऑफ़र करता है जिन्हें समझने का प्रमाण आपने अभी तक नहीं दिया, ईमानदारी से ग्रेड करता है और नतीजा दर्ज करता है:

```text
आप     > हाँ, कमिट से पहले मेरा क्विज़ लो
एजेंट  > (चलाता है: grokmap quiz --uncommitted)
         सवाल 1/3. पेमेंट प्रोवाइडर पैसे काट चुका है, उसके बाद चार्ज रिक्वेस्ट टाइम आउट हो गई।
         दोबारा कोशिश करने पर ग्राहक से दो बार पैसे कटने से क्या रोकता है?
आप     > idempotency key: यह ऑर्डर id और रकम का हैश है, इसलिए दोबारा कोशिश में वही key जाती है
एजेंट  > सही (1/1). प्रोवाइडर वही Idempotency-Key देखकर पहला चार्ज लौटा देता है।
         सवाल 2/3. कार्ड HTTP 402 के साथ रिजेक्ट हुआ। हम API को कितनी बार कॉल करते हैं, और क्यों?
आप     > तीन बार? retry डेकोरेटर की वजह से
एजेंट  > पूरी तरह नहीं (0/1). 4xx एरर retryable=False के साथ आते हैं और डेकोरेटर उन्हें तुरंत
         आगे फेंक देता है, इसलिए सिर्फ़ एक कॉल होती है। दोबारा सिर्फ़ 5xx और नेटवर्क एरर पर कोशिश होती है।
         …
एजेंट  > स्कोर 0.67. दर्ज किया (grokmap mark … --score 0.67 --method quiz)।
```

समझ **हर लाइन** के हिसाब से ट्रैक होती है। अगर बाद में एजेंट वह लाइन दोबारा लिख दे जिस पर आपका क्विज़ हुआ था, तो वह लाइन फिर से नया, बिना समझा कोड गिनी जाती है। 180 दिन से पुरानी समझ *धुंधली होती* दिखती है।

## इंस्टॉल करें

```bash
pipx install grokmap        # pip install grokmap
uvx grokmap status          # no install
```

बस Python 3.11+ और git चाहिए। कोई और डिपेंडेंसी नहीं, कोई नेटवर्क कॉल नहीं, आपकी मशीन से कुछ भी बाहर नहीं जाता।

### अपने कोडिंग एजेंट में स्किल जोड़ें

**Claude Code:**

```text
/plugin install grokmap --marketplace Aadithya-kl/grokmap
```

(या `/plugin marketplace add Aadithya-kl/grokmap`, फिर `/plugin install grokmap@grokmap`)। प्लगइन MCP सर्वर को `uvx` से चलाता है, इसलिए इसके लिए [uv](https://docs.astral.sh/uv/) चाहिए।

**कोई भी एजेंट जो `SKILL.md` फ़ाइलें पढ़ता है** (Codex, Cursor, Gemini CLI, OpenCode…):

```bash
npx skills add Aadithya-kl/grokmap
```

फिर बस कहें **"payments मॉड्यूल पर मेरा क्विज़ लो"**, या बदलाव पूरा होने पर एजेंट को ख़ुद पूछने दें।

### MCP सर्वर: बदलाव से पहले एजेंट जाँच करे

स्किल एजेंट को आपका क्विज़ लेना सिखाती है। MCP सर्वर इससे आगे जाता है: कोड बदलने से पहले एजेंट पूछ सकता है **"क्या इस टीम में कोई इसे सच में समझता है?"** और जवाब ना हो तो ज़्यादा सावधानी बरत सकता है।

```json
{
  "mcpServers": {
    "grokmap": { "command": "uvx", "args": ["grokmap-mcp"] }
  }
}
```

[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_grokmap-0098FF?logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=grokmap&config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22grokmap-mcp%22%5D%7D)
[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=grokmap&config=eyJjb21tYW5kIjogInV2eCIsICJhcmdzIjogWyJncm9rbWFwLW1jcCJdfQ==)

यह ब्लॉक Claude Desktop, Cursor (`.cursor/mcp.json`), Windsurf और ज़्यादातर दूसरे क्लाइंट में काम करता है। बाकी जगह:

```bash
claude mcp add grokmap -- uvx grokmap-mcp      # Claude Code
codex mcp add grokmap -- uvx grokmap-mcp       # Codex CLI
code --add-mcp '{"name":"grokmap","command":"uvx","args":["grokmap-mcp"]}'   # VS Code
```

| टूल | एजेंट को क्या मिलता है |
|---|---|
| `comprehension_risk` | जिन फ़ाइलों को वह बदलने वाला है उनके लिए: *none* से *very high* तक जोखिम का स्तर, कौन उन्हें समझता है, और क्या करना चाहिए (बदलाव समझाना, diff छोटा रखना, क्विज़ ऑफ़र करना)। |
| `repo_status` | कर्ज़, AI का हिस्सा और सबसे जोखिम वाली फ़ाइलें। |
| `who_understands` | किसने किसी फ़ाइल या फ़ोल्डर को समझने का प्रमाण दिया है, ताकि पता हो किससे पूछें। |
| `quiz_brief` | ठीक वे लाइनें जिन्हें समझने का प्रमाण आपने नहीं दिया, साथ में ग्रेडिंग के नियम। |
| `record_understanding` | क्विज़, व्याख्या, रिव्यू या पेयरिंग का नतीजा साझा लेजर में दर्ज करता है। लिखने वाला अकेला टूल। |
| `pr_comprehension` | किसी ब्रांच में जुड़ी AI की लाइनें और उनमें से कितनी समझी गई हैं। |
| `ai_trend` | हर हफ़्ते या महीने जुड़े कोड में से किस एजेंट ने कितना लिखा। |

सब कुछ आपके git इतिहास पर लोकल चलता है: कोई नेटवर्क कॉल नहीं, कोई API key नहीं।

### VS Code एक्सटेंशन: डैशबोर्ड, क्विज़ और हाशिये में रंग

[Grok-map एक्सटेंशन](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap) साइडबार में एक **Grok-map पैनल** जोड़ता है, जिसे एडिटर टैब में भी खोला जा सकता है:

- **रिपॉज़िटरी:** किसी भी रिपॉज़िटरी को फ़ोल्डर की तरह खोले बिना चुनें।
- **डैशबोर्ड:** AI के लिखे कोड का कितना हिस्सा कोई समझता है, और किन फ़ाइलों पर ध्यान चाहिए।
- **क्विज़:** वहीं दें। सवाल VS Code में पहले से मौजूद AI मॉडल (जैसे Copilot) लिखता और ग्रेड करता है, और नतीजा सीधे लेजर में जाता है।
- **यह ब्रांच:** आपकी ब्रांच में जुड़ी AI की वे लाइनें जिन्हें आपने अभी नहीं जाँचा, और **push से पहले मेरा क्विज़ लें**।
- **प्रगति और क्रिटिकल पाथ:** इस हफ़्ते आपने और टीम ने कितना जाँचा, समझे गए हिस्से का ट्रेंड, और क्रिटिकल फ़ोल्डर जो सबसे पहले दिखते और पूछे जाते हैं।
- **भाषा:** पैनल VS Code की भाषा अपनाता है, और सेटिंग्स में इसे बदला जा सकता है। क्विज़ के सवाल भी आपकी भाषा में आते हैं।

![Grok-map VS Code](../vscode-panel.png)

एडिटर के हाशिये में AI की हर लाइन रंगी होती है: **लाल** जहाँ किसी ने नहीं जाँचा, **नारंगी** जहाँ सिर्फ़ सरसरी नज़र डाली गई, **पीला** जहाँ समझ धुंधली हो रही है, **हरा** जहाँ किसी ने समझने का प्रमाण दिया है। किसी ब्लॉक पर माउस ले जाएँ और देखें कि किस एजेंट ने किस कमिट में उसे लिखा और उसे कौन समझता है।

एक्सटेंशन व्यू में **Grok-map** खोजें और इंस्टॉल पर क्लिक करें, या `code --install-extension aadithya-kl.grokmap` चलाएँ।

## जल्दी शुरुआत

```bash
cd your-repo
grokmap init              # .grokmap.toml + ledger
grokmap status
grokmap report --open     # HTML heatmap
grokmap quiz src/payments/client.py
```

`.grokmap/ledger.jsonl` कमिट करें ताकि पूरी टीम एक ही नक्शा साझा करे। इसमें हर लाइन पर एक JSON ऑब्जेक्ट है और `merge=union` git नियम है, इसलिए merge में टकराव नहीं होता।

## यह कैसे काम करता है

1. **श्रेय।** हर ट्रैक की गई टेक्स्ट फ़ाइल के लिए `git blame -w`, `HEAD` की हर लाइन को उस कमिट से जोड़ता है जिसने उसे आख़िरी बार बदला। ख़ाली लाइनें और अकेले ब्रैकेट गिने नहीं जाते।
2. **AI की पहचान।** कोई कमिट तभी AI का लिखा माना जाता है जब उसमें टूल का अपना छोड़ा हुआ सबूत हो: जैसे `Co-Authored-By: Claude`, लेखक के रूप में Copilot कोडिंग एजेंट, `cursoragent@cursor.com` या `(aider)`। आप `.grokmap.toml` में अपने नियम भी जोड़ सकते हैं। Squash merge सह-लेखक ट्रेलर बनाए रखते हैं, इसलिए आम GitHub वर्कफ़्लो में भी पहचान काम करती है।
3. **समझ।** लेजर की हर एंट्री में उन लाइनों के छोटे हैश होते हैं जिन पर क्विज़ हुआ। किसी ने लाइन के मौजूदा कंटेंट पर क्विज़ पास किया हो तो वह *समझी गई* है, कम स्कोर या सिर्फ़ रिव्यू पर *सरसरी देखी गई*, और पास `decay_days` से पुराना हो तो *धुंधली होती*।
4. **कर्ज़** = बिना पढ़ी AI लाइनें + ½ × (सरसरी देखी गई + धुंधली होती AI लाइनें), भाग सभी अर्थपूर्ण लाइनें।

## अक्सर पूछे जाने वाले सवाल

**क्या यह निगरानी है?** नहीं। Grok-map *कोड* मापता है, लोगों को नहीं। जब तक कोई ख़ुद न कहे, उसका क्विज़ नहीं होता; लेजर में सिर्फ़ वही होता है जो लोगों ने दर्ज करना चुना; और मुख्य आँकड़ा कोडबेस के बारे में है। अगर आपकी टीम इसका इस्तेमाल लोगों की रैंकिंग के लिए करेगी, तो इसे न अपनाएँ।

**चैट विंडो से पेस्ट किए गए AI कोड का क्या?** Grok-map उसे नहीं देख सकता, इसलिए वह इंसान का लिखा गिना जाता है। पहचान जानबूझकर सावधान रखी गई है: यह सिर्फ़ असली सबूत वाले कमिट चिह्नित करती है और कोड की शैली से कभी अंदाज़ा नहीं लगाती। `AI-Assisted:` ट्रेलर (या आपका अपना पैटर्न) जोड़ने से आगे के लिए यह ठीक हो जाता है।

**क्या क्विज़ मेरा कोड कहीं भेजता है?** Grok-map ख़ुद कोई नेटवर्क कॉल नहीं करता। आपका कोडिंग एजेंट क्विज़ ब्रीफ़ वैसे ही पढ़ता है जैसे वह बाकी फ़ाइलें पढ़ता है जिन पर वह पहले से काम कर रहा है।

## और जानें

कमांड की सूची, CI और PR कमेंट में इस्तेमाल, कॉन्फ़िगरेशन के विकल्प और योगदान का तरीका [अंग्रेज़ी README](../../README.md) में है। लाइसेंस: MIT।
