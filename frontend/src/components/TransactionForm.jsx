import { useEffect, useState } from "react";

function TransactionForm({
    show,
    onClose,
    onSave,
    transaction,
}) {
    const [formData, setFormData] = useState({
        date: "",
        description: "",
        amount: "",
        transaction_type: "Expense",
        category: "",
        source: "Manual",
    });

    useEffect(() => {
        if (transaction) {
            setFormData(transaction);
        } else {
            setFormData({
                date: "",
                description: "",
                amount: "",
                transaction_type: "Expense",
                category: "",
                source: "Manual",
            });
        }
    }, [transaction]);

    const handleChange = (e) => {
        setFormData({
            ...formData,
            [e.target.name]: e.target.value,
        });
    };

    const handleSubmit = (e) => {
        e.preventDefault();
        onSave(formData);
    };

    if (!show) return null;

    return (
        <div
            className="modal d-block"
            style={{ background: "rgba(15,23,42,0.55)" }}
        >
            <div className="modal-dialog modal-lg modal-dialog-centered">

                <div className="modal-content border-0 rounded-4 shadow-lg">

                    <div className="modal-header border-0 pb-0">

                        <h4 className="fw-bold">

                            {transaction
                                ? "Edit Transaction"
                                : "Add New Transaction"}

                        </h4>

                        <button
                            className="btn-close"
                            onClick={onClose}
                        ></button>

                    </div>

                    <form onSubmit={handleSubmit}>

                        <div className="modal-body px-4">

                            {/* Description */}

                            <div className="mb-3">

                                <label className="form-label fw-semibold">

                                    Description

                                </label>

                                <input
                                    type="text"
                                    name="description"
                                    className="form-control form-control-lg"
                                    placeholder="Enter description"
                                    value={formData.description}
                                    onChange={handleChange}
                                    required
                                />

                            </div>

                            <div className="row">

                                {/* Amount */}

                                <div className="col-md-6 mb-3">

                                    <label className="form-label fw-semibold">

                                        Amount

                                    </label>

                                    <input
                                        type="number"
                                        name="amount"
                                        className="form-control form-control-lg"
                                        placeholder="₹ 0.00"
                                        value={formData.amount}
                                        onChange={handleChange}
                                        required
                                    />

                                </div>

                                {/* Date */}

                                <div className="col-md-6 mb-3">

                                    <label className="form-label fw-semibold">

                                        Date

                                    </label>

                                    <input
                                        type="date"
                                        name="date"
                                        className="form-control form-control-lg"
                                        value={formData.date}
                                        onChange={handleChange}
                                        required
                                    />

                                </div>

                            </div>

                            <div className="row">

                                {/* Category */}

                                <div className="col-md-6 mb-3">

                                    <label className="form-label fw-semibold">

                                        Category

                                    </label>

                                    <select
                                        name="category"
                                        className="form-select form-select-lg"
                                        value={formData.category}
                                        onChange={handleChange}
                                    >
                                        <option value="">Select Category</option>

                                        <option>Food</option>
                                        <option>Transportation</option>
                                        <option>Shopping</option>
                                        <option>Entertainment</option>
                                        <option>Utilities</option>
                                        <option>Healthcare</option>
                                        <option>Education</option>
                                        <option>Salary</option>
                                        <option>Investment</option>
                                        <option>Rent</option>
                                        <option>Insurance</option>
                                        <option>Personal & Gifts</option>
                                        <option>Travel</option>
                                        <option>Others</option>

                                    </select>

                                </div>

                                {/* Type */}

                                <div className="col-md-6 mb-3">

                                    <label className="form-label fw-semibold">

                                        Transaction Type

                                    </label>

                                    <select
                                        name="transaction_type"
                                        className="form-select form-select-lg"
                                        value={formData.transaction_type}
                                        onChange={handleChange}
                                    >
                                        <option>Income</option>
                                        <option>Expense</option>
                                    </select>

                                </div>

                            </div>

                            {/* Source */}

                            <div className="mb-3">

                                <label className="form-label fw-semibold">

                                    Source

                                </label>

                                <input
                                    type="text"
                                    className="form-control form-control-lg bg-light"
                                    value={formData.source}
                                    readOnly
                                />

                            </div>

                        </div>

                        <div className="modal-footer border-0 px-4 pb-4">

                            <button
                                type="button"
                                className="btn btn-light px-4"
                                onClick={onClose}
                            >
                                Cancel
                            </button>

                            <button
                                type="submit"
                                className="btn btn-primary px-4"
                            >
                                {transaction
                                    ? "Update Transaction"
                                    : "Save Transaction"}
                            </button>

                        </div>

                    </form>

                </div>

            </div>
        </div>
    );
}

export default TransactionForm;