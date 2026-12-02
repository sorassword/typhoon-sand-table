<div align="center">

# 台風サンドテーブル · Typhoon Sand Table

**75年分の台風の進路を、よみがえった3Dプリンターが砂に描く。**

<img src="docs/media/machine_running.webp" width="760" alt="台風の進路を描くマシンとノートPCの画面">

[English](README.md)

</div>

## これは何か

IBTrACS（NOAA）の観測データから台風の進路を取り出し、Gコードに変換して、トレイの下に隠れた磁石で砂の上のパックを動かす「データ彫刻」です。3Dプリントした日本地図の上を、台風が一つずつ進み、上陸の瞬間を迎えます。

毎年およそ3つの台風が日本に上陸します（私たちの集計では1977年以降141回、年平均3.1回。気象庁の平年値は3.0回）。画面の数字は読み流せても、目の前で砂を削りながら自分の地域に向かってくる台風は読み流せません。

> 毎年およそ3つの台風が日本に上陸する。**あなたの備えは？**

## 特徴

- **本物のデータ**：1951〜2026年の2,715個の嵐。上陸は気象庁の定義（台風の中心が北海道・本州・四国・九州の海岸線に達した時点）で判定し、2004年10回・2019年5回という気象庁の数字を再現。
- **古い3Dプリンターの再生**：制御基板のないプリンターのフレームを、Arduino Mega 2560 と A4988 ドライバー3個、自作のGコード・ファームウェアで動かしています。
- **見えない仕組み**：505 × 505 mm の地図トレイの下をキャリッジが磁石を運び、上には砂と島とUFO型のパックだけが見えます。
- **依存なしのソフトウェア**：ノートPCアプリは Python 標準ライブラリだけで動きます（実機用に pyserial のみ）。
- **防災につなげる**：9地域を警戒レベルの5色で表示し、地域ごとの備えを日本語と英語で紹介します（※独自の指標で、現在の警報ではありません）。

## すぐに試す（機械なし）

Python 3.8 以上があれば動きます。

```bash
git clone https://github.com/sorassword/typhoon-sand-table.git
cd typhoon-sand-table/app
python3 app.py --sim
```

ブラウザで <http://localhost:8765> が開きます。年（例：2004 や 2019）を選んで「この年を描く」を押してください。Windows では `py app.py --sim`、終了は `Ctrl+C` です。

## もっと知る

- 仕組みと構成：[README.md](README.md#how-it-works)
- 配線・電源・調整：[docs/hardware.md](docs/hardware.md)
- データと方法：[data/README.md](data/README.md)

## 制作

**Arian Sharifi-Tabar**・**Yusuke Tomida**（Muros Week Tokyo 2026）

データ：IBTrACS v04r01（NOAA NCEI）、Natural Earth、地球地図日本（国土地理院）via dataofjapan/land。
