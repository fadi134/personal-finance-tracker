import CategorySuggestion from "./CategorySuggestion";
import { useEffect, useState } from "react";
import { getCategories } from "../services/categoryService";

import { transactionPayload } from "../utils/transactionPayload";

const initialFormData = {
    date: "",
    description: "",
    amount: "",
    transaction_type: "Expense",
    category: "",
    source: "Manual",
    notes: "",
};

function TransactionForm({
    show,
    onClose,
    onSave,
    transaction,
    saving = false,
    error = "",
}) {
    const [formData, setFormData] = useState({
        ...initialFormData,
    });

    const [categories, setCategories] = useState([]);
    const [loadedType, setLoadedType] = useState(null);
    const [categoryLoading, setCategoryLoading] = useState(true);
    const [categoryError, setCategoryError] = useState("");
    const [retryCount, setRetryCount] = useState(0);

    // Initialize form whenever the modal opens.
    useEffect(() => {
        if (!show) return;

        if (transaction) {
            setFormData({
                date: transaction.date ?? "",
                description: transaction.description ?? "",
                amount: transaction.amount ?? "",
                transaction_type:
                    transaction.transaction_type ?? "Expense",
                category: transaction.category ?? "",
                source: transaction.source ?? "Manual",
                notes: transaction.notes ?? "",
            });
        } else {
            setFormData({ ...initialFormData });
        }
    }, [show, transaction]);

    // Load categories from the backend.
    useEffect(() => {
        if (!show) return;

        let active = true;
        const requestedType = formData.transaction_type;

        const loadCategories = async () => {
            setCategoryLoading(true);
            setCategoryError("");
            setCategories([]);
            setLoadedType(null);

            try {
                const data = await getCategories(requestedType);

                if (!Array.isArray(data) ||
                    !data.every((item) => typeof item === "string")) {
                    throw new Error("Invalid category response");
                }

                if (!active) return;

                setCategories(data);
                setLoadedType(requestedType);

            } catch (error) {
                if (!active) return;

                setCategoryError(
                    "Unable to load categories. Please try again."
                );
            } finally {
                if (active) {
                    setCategoryLoading(false);
                }
            }
        };

        loadCategories();

        return () => {
            active = false;
        };
    }, [show, formData.transaction_type, retryCount]);

    const handleChange = (e) => {
        const { name, value } = e.target;

        setFormData((previous) => ({
            ...previous,
            [name]: value,

            // Reset category when transaction type changes.
            ...(name === "transaction_type"
                ? { category: "" }
                : {}),
        }));
    };

    const categoriesReady =
        !categoryLoading &&
        !categoryError &&
        loadedType === formData.transaction_type;

    const categoryValid =
        categoriesReady &&
        (categories.includes(formData.category) || (!transaction && !formData.category) ||
            (transaction && !formData.category && !transaction.category && formData.transaction_type === transaction.transaction_type));

    const handleSubmit = (e) => {
        e.preventDefault();

        if (!categoryValid || saving) return;
        onSave(transactionPayload(formData, transaction));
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
                            type="button"
                            className="btn-close"
                            aria-label="Close"
                            onClick={onClose}
                            disabled={saving}
                        />

                    </div>

                    <form onSubmit={handleSubmit}>

                        <div className="modal-body px-4">
                            {error && <div className="alert alert-danger" role="alert">{error}</div>}

                            {/* Description */}

                            <div className="mb-3">

                                <label className="form-label fw-semibold">
                                    Description
                                </label>

                                <input
                                    type="text"
                                    name="description"
                                    maxLength={255}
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
                                        step="0.01"
                                        min="0.01"
                                        max="9999999999.99"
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

                                {/* Transaction Type */}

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
                                        <option value="Income">
                                            Income
                                        </option>

                                        <option value="Expense">
                                            Expense
                                        </option>

                                    </select>

                                </div>

                                {/* Dynamic Category */}

                                <div className="col-md-6 mb-3">

                                    <label className="form-label fw-semibold">
                                        Category
                                    </label>

                                    <select
                                        name="category"
                                        className="form-select form-select-lg"
                                        value={
                                            categoryValid
                                                ? formData.category
                                                : ""
                                        }
                                        onChange={handleChange}
                                        disabled={!categoriesReady || saving}
                                        required={!!transaction && (!!transaction.category || formData.transaction_type !== transaction.transaction_type)}
                                    >

                                        <option value="">
                                            {categoryLoading
                                                ? "Loading categories..."
                                                : categoryError
                                                    ? "Categories unavailable"
                                                    : transaction ? "Select Category" : "Automatic categorization"}
                                        </option>

                                        {categoriesReady &&
                                            categories.map((category) => (
                                                <option
                                                    key={category}
                                                    value={category}
                                                >
                                                    {category}
                                                </option>
                                            ))}

                                    </select>

                                    {categoryError && (
                                        <div className="mt-2">

                                            <small className="text-danger">
                                                {categoryError}
                                            </small>

                                            <button
                                                type="button"
                                                className="btn btn-link btn-sm"
                                                onClick={() =>
                                                    setRetryCount(
                                                        (count) => count + 1
                                                    )
                                                }
                                            >
                                                Retry
                                            </button>

                                        </div>
                                    )}

                                    {categoriesReady &&
                                        formData.category &&
                                        !categoryValid && (
                                            <small className="text-warning">
                                                Previous category is no longer
                                                available. Select a valid category.
                                            </small>
                                        )}

                                </div>

                            </div>

                            <div className="mb-3">
                                <label className="form-label fw-semibold" htmlFor="transaction-notes">Notes (optional)</label>
                                <textarea id="transaction-notes" name="notes" className="form-control" value={formData.notes} onChange={handleChange} disabled={saving} />
                            </div>
                            {!transaction && <CategorySuggestion description={formData.description} type={formData.transaction_type} categories={categories} ready={categoriesReady} saving={saving} onChoose={(category) => setFormData(previous => ({ ...previous, category }))} />}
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
                            disabled={saving}
                            >
                                Cancel
                            </button>

                            <button
                                type="submit"
                                className="btn btn-primary px-4"
                                disabled={!categoryValid || saving}
                            >
                                {saving ? "Saving..." : transaction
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