"""Build explicit allowlisted zip packages; never include local secrets."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from version import ud_plugin_version

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"dist"
PLUGIN=["main.py","version.py","controller.py","transport.py","config.py","bridge.py",
        "protocol.py","install.sh","requirements.txt","arduino_mqtt.iox_plugin.json",
        "README.md","INSTALL.md","LICENSE","PROJECT_STATUS.md","POLYGLOT_CONFIG.md","BENCH_TEST.md","FIRMWARE_PROTOCOL.md",
        "profile/editor/editor.xml","profile/nodedef/nodedef.xml","profile/nls/en_us.txt"]
FIRMWARE=["library.properties","README.md","LICENSE","src/ISYarduino.h","src/ISYarduino.cpp",
          "examples/BenchTest/BenchTest.ino","examples/BenchTest/secrets.example.h"]


def archive(name,base,files,prefix=""):
    path=OUT/name
    with ZipFile(path,"w",compression=ZIP_DEFLATED) as z:
        for file in files:
            z.write(base/file,prefix+file)
    with ZipFile(path) as z:
        assert z.testzip() is None
        assert set(z.namelist())=={prefix+f for f in files}
    print(path)


if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    archive(f"Arduino-MQTT-eisy-{ud_plugin_version}-bench.zip",ROOT,PLUGIN)
    archive("ISYarduino-2.0.0-bench.zip",ROOT/"firmware/ISYarduino",FIRMWARE,"ISYarduino/")
