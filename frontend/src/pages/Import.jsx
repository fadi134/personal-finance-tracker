import { useState } from "react";
import MainLayout from "../layouts/MainLayout";
import { uploadPDF, uploadCSV } from "../services/importService";

function Import() {
    const [file, setFile] = useState(null);
    const [bank, setBank] = useState("canara");
    const [result, setResult] = useState(null);
    const [loading, setLoading] = useState(false);

    const handleUpload = async (type) => {
        if (!file) {
            alert("Please select a file.");
            return;
        }

        try {
            setLoading(true);

            let response;

            if (type === "pdf") {
                response = await uploadPDF(file, bank);
            } else {
                response = await uploadCSV(file);
            }

            console.log("Import Result:", response);
            setResult(response);

        } catch (err) {

            console.error(err);

            setResult({
                message: "Import failed.",
                imported: 0,
                skipped_duplicates: 0,
            });

        } finally {

            setLoading(false);

        }
    };

    return (
        <MainLayout>

            <div className="d-flex justify-content-between align-items-center mb-4">

                <div>

                    <h2 className="fw-bold">
                        Import Bank Statement
                    </h2>

                    <p className="text-muted">
                        Upload your PDF or CSV statement to automatically import transactions.
                    </p>

                </div>

            </div>

            <div className="card border-0 shadow rounded-4 p-4">

                <div className="mb-4">

                    <label className="form-label fw-semibold">

                        Select Bank

                    </label>

                    <select
                        className="form-select form-select-lg"
                        value={bank}
                        onChange={(e) => setBank(e.target.value)}
                    >

                        <option value="canara">🏦 Canara Bank</option>
                        <option value="sbi">🏦 State Bank of India</option>
                        <option value="hdfc">🏦 HDFC Bank</option>
                        <option value="icici">🏦 ICICI Bank</option>
                        <option value="axis">🏦 Axis Bank</option>
                        <option value="federal">🏦 Federal Bank</option>
                        <option value="union">🏦 Union Bank</option>
                        <option value="bob">🏦 Bank of Baroda</option>

                    </select>

                </div>

                <div
                    className="border border-2 rounded-4 text-center p-5 mb-4"
                    style={{
                        borderStyle: "dashed",
                        background: "#F8FAFC",
                    }}
                >

                    <div style={{ fontSize: "60px" }}>
                        📄
                    </div>

                    <h4 className="mt-3 fw-bold">
                        Upload Statement
                    </h4>

                    <p className="text-muted">
                        Choose a PDF or CSV statement from your computer
                    </p>

                    <input
                        type="file"
                        className="form-control mt-4"
                        accept=".pdf,.csv"
                        onChange={(e) => setFile(e.target.files[0])}
                    />

                </div>

                {file && (

                    <div className="card bg-light border-0 rounded-4 mb-4">

                        <div className="card-body">

                            <div className="d-flex justify-content-between align-items-center">

                                <div>

                                    <h6 className="mb-1">

                                        📄 {file.name}

                                    </h6>

                                    <small className="text-muted">

                                        {(file.size / 1024).toFixed(2)} KB

                                    </small>

                                </div>

                                <span className="badge bg-primary px-3 py-2">

                                    Ready

                                </span>

                            </div>

                        </div>

                    </div>

                )}

                {loading && (

                    <div className="text-center py-5">

                        <div
                            className="spinner-border text-primary"
                            style={{
                                width: "4rem",
                                height: "4rem",
                            }}
                        ></div>

                        <h4 className="mt-4">

                            Processing Statement...

                        </h4>

                        <p className="text-muted">

                            Detecting merchants...

                            <br />

                            Categorizing transactions...

                            <br />

                            Checking duplicates...

                        </p>

                    </div>

                )}

                <div className="d-grid gap-3">

                    <button
                        className="btn btn-primary btn-lg rounded-3"
                        onClick={() => handleUpload("pdf")}
                        disabled={loading}
                    >

                        Upload PDF Statement

                    </button>

                    <button
                        className="btn btn-outline-success btn-lg rounded-3"
                        onClick={() => handleUpload("csv")}
                        disabled={loading}
                    >

                        Upload CSV Statement

                    </button>

                </div>

                {result && (

                    <>

                        <div className="row mt-5">

                            <div className="col-md-4">

                                <div className="card border-0 shadow-sm rounded-4">

                                    <div className="card-body text-center">

                                        <h2 className="text-success">

                                            {result.imported}

                                        </h2>

                                        <p className="mb-0">

                                            Imported

                                        </p>

                                    </div>

                                </div>

                            </div>

                            <div className="col-md-4">

                                <div className="card border-0 shadow-sm rounded-4">

                                    <div className="card-body text-center">

                                        <h2 className="text-warning">

                                            {result.skipped_duplicates}

                                        </h2>

                                        <p className="mb-0">

                                            Duplicates

                                        </p>

                                    </div>

                                </div>

                            </div>

                            <div className="col-md-4">

                                <div className="card border-0 shadow-sm rounded-4">

                                    <div className="card-body text-center">

                                        <h2 className="text-primary">

                                            {(result.imported || 0) + (result.skipped_duplicates || 0)}

                                        </h2>

                                        <p className="mb-0">

                                            Processed

                                        </p>

                                    </div>

                                </div>

                            </div>

                        </div>

                        {result.imported === 0 ? (

                            <div className="alert alert-warning rounded-4 mt-4">

                                <h5>

                                    ⚠ No New Transactions

                                </h5>

                                This statement has already been imported.

                            </div>

                        ) : (

                            <div className="alert alert-success rounded-4 mt-4">

                                <h5>

                                    🎉 Import Successful

                                </h5>

                                {result.imported} new transaction(s) imported successfully.

                            </div>

                        )}

                    </>

                )}

            </div>

        </MainLayout>
    );
}

export default Import;