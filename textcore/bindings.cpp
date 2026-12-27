#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "textcore.hpp"

namespace py = pybind11;

PYBIND11_MODULE(textcore, m) {
    m.doc()="C++ library for text analysis";
    m.def("normalize", &textcore::normalize, py::arg("text"));
    m.def("levenshtein", &textcore::levenshtein, py::arg("a"), py::arg("b"));
    m.def("shingles", &textcore::shingles, py::arg("text"), py::arg("k")=3);
    m.def("jaccard", &textcore::jaccard, py::arg("a"), py::arg("b"), py::arg("k")=3);
    m.def("find_duplicates", &textcore::find_duplicates, py::arg("texts"), py::arg("threshold")=0.8, py::arg("shingle_k")=3, py::call_guard<py::gil_scoped_release>());
}