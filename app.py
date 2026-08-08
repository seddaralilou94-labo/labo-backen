import os
import subprocess
import tempfile
import uuid

from flask import Flask, request, send_file, jsonify
from flask_cors import CORS

app = Flask(__name__)

# Autorise les appels depuis votre site Labo. Ajoutez ici votre futur domaine
# labo-pdf.app une fois acheté, en plus de l'URL Netlify de test.
#
# Important : flask-cors interprète ces chaînes comme des expressions
# régulières, pas comme des jokers façon "*.netlify.app". Elles doivent donc
# être écrites en syntaxe regex (d'où le "^...$" et le "\." pour un point
# littéral) — sinon les vraies requêtes du navigateur seraient bloquées.
CORS(app, resources={r"/compress": {"origins": [
    r"^https://labo-pdf\.app$",
    r"^https://[a-zA-Z0-9-]+\.netlify\.app$",
]}})

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 Mo, à ajuster si besoin

# /screen  -> plus compressé (72 dpi images)
# /ebook   -> bon compromis qualité/taille (150 dpi) -- réglage par défaut
# /printer -> haute qualité (300 dpi)
QUALITY_PRESETS = {"screen": "/screen", "ebook": "/ebook", "printer": "/printer"}


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/compress", methods=["POST"])
def compress():
    if "file" not in request.files:
        return jsonify({"error": "Aucun fichier reçu."}), 400

    file = request.files["file"]
    if file.filename == "" or not file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Le fichier doit être un PDF."}), 400

    quality = request.form.get("quality", "ebook")
    gs_quality = QUALITY_PRESETS.get(quality, "/ebook")

    file.seek(0, os.SEEK_END)
    size = file.tell()
    file.seek(0)
    if size > MAX_FILE_SIZE:
        return jsonify({"error": "Fichier trop volumineux (max 50 Mo)."}), 413

    job_id = uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as tmp:
        input_path = os.path.join(tmp, f"{job_id}-in.pdf")
        output_path = os.path.join(tmp, f"{job_id}-out.pdf")
        file.save(input_path)

        gs_cmd = [
            "gs",
            "-sDEVICE=pdfwrite",
            "-dCompatibilityLevel=1.4",
            f"-dPDFSETTINGS={gs_quality}",
            "-dNOPAUSE",
            "-dQUIET",
            "-dBATCH",
            f"-sOutputFile={output_path}",
            input_path,
        ]

        try:
            subprocess.run(gs_cmd, check=True, timeout=120)
        except subprocess.CalledProcessError:
            return jsonify({"error": "La compression a échoué (Ghostscript)."}), 500
        except subprocess.TimeoutExpired:
            return jsonify({"error": "La compression a pris trop de temps."}), 504

        if not os.path.exists(output_path):
            return jsonify({"error": "Le fichier compressé n'a pas pu être généré."}), 500

        # Renvoie le fichier compressé, puis le dossier temporaire (et son
        # contenu) est automatiquement supprimé à la sortie du bloc "with".
        return send_file(
            output_path,
            mimetype="application/pdf",
            as_attachment=True,
            download_name="compresse.pdf",
        )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
